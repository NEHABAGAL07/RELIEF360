import asyncio
import json
import logging
import re
import time
from typing import Any, AsyncIterator, Callable, Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse
from google import genai
from google.genai import errors as genai_errors, types
from openai import (
    APIConnectionError,
    APIError as OpenAIAPIError,
    APITimeoutError,
    AsyncOpenAI,
)

from copilot_llm.config import (
    CopilotLLMSettings,
    get_copilot_settings,
    is_gemini_configured,
    is_nvidia_configured,
    is_tavily_configured,
    resolve_primary_provider,
)
from copilot_llm.context_manager import (
    CopilotUIContext,
    build_compact_system_prompt,
    get_session_store,
    sanitize_untrusted_text,
)
from copilot_llm.file_handler import (
    AttachmentProcessingError,
    ValidatedAttachment,
    build_multimodal_parts,
)
from copilot_llm.prompts import (
    NEWS_UNAVAILABLE_REPLY,
    build_tavily_evidence_note,
    sanitize_evidence_for_llm,
)
from copilot_llm.tool_registry import (
    LiveWebSearchArgs,
    SessionFactory,
    _TOOL_REGISTRY,
    execute_tool_call,
    execute_tools_parallel,
    get_gemini_tools,
)

logger = logging.getLogger("relief360.copilot_llm")


def _redact_secret(text: str, secret: Optional[str]) -> str:
    msg = str(text)
    if secret and len(secret) >= 6:
        msg = msg.replace(secret, "[REDACTED_KEY]")
    return msg


def _classify_gemini_error(exc: Exception, secret: Optional[str] = None) -> Tuple[str, str, bool]:
    """Return (error_code, safe_user_message, retryable)."""
    if isinstance(exc, asyncio.TimeoutError):
        logger.warning("Gemini request timed out: %s", _redact_secret(str(exc), secret))
        return (
            "timeout",
            "Sarthi timed out while analyzing disaster data. Please try again.",
            True,
        )
    if isinstance(exc, genai_errors.APIError):
        code = getattr(exc, "code", None)
        msg_lower = str(exc).lower()
        logger.warning(
            "Gemini APIError status=%s detail=%s",
            code,
            _redact_secret(str(exc), secret)[:300],
        )
        if code == 429 or "resource_exhausted" in msg_lower or "quota" in msg_lower or "rate limit" in msg_lower:
            return (
                "rate_limited",
                "Sarthi is temporarily unavailable due to high demand. Please try again.",
                True,
            )
        if code in (401, 403) or "api key not valid" in msg_lower or "permission" in msg_lower:
            return (
                "invalid_api_key",
                "Sarthi is temporarily unavailable. Please try again.",
                False,
            )
        if code in (500, 502, 503, 504):
            return (
                "upstream_unavailable",
                "Sarthi is temporarily unavailable. Please try again.",
                True,
            )
        return (
            "gemini_api_error",
            "Sarthi is temporarily unavailable. Please try again.",
            False,
        )
    logger.warning("Sarthi orchestrator unexpected error: %s", _redact_secret(repr(exc), secret))
    return (
        "copilot_error",
        "Sarthi is temporarily unavailable. Please try again.",
        False,
    )


def _classify_openai_error(exc: Exception, secret: Optional[str] = None) -> Tuple[str, str, bool]:
    """Return (error_code, safe_user_message, retryable) for OpenAI-compatible upstream calls."""
    if isinstance(exc, (asyncio.TimeoutError, APITimeoutError)):
        logger.warning("OpenAI-compatible request timed out: %s", _redact_secret(str(exc), secret))
        return (
            "timeout",
            "Sarthi timed out while analyzing disaster data. Please try again.",
            True,
        )
    if isinstance(exc, APIConnectionError):
        logger.warning("OpenAI-compatible connection error: %s", _redact_secret(str(exc), secret))
        return (
            "upstream_unavailable",
            "Sarthi is temporarily unavailable. Please try again.",
            True,
        )
    if isinstance(exc, OpenAIAPIError):
        status = getattr(exc, "status_code", None)
        msg_lower = str(exc).lower()
        logger.warning(
            "OpenAI-compatible APIError status=%s detail=%s",
            status,
            _redact_secret(str(exc), secret)[:300],
        )
        if status == 429 or "rate limit" in msg_lower or "quota" in msg_lower or "too many requests" in msg_lower:
            return (
                "rate_limited",
                "Sarthi is temporarily unavailable due to high demand. Please try again.",
                True,
            )
        if status in (401, 403) or "unauthorized" in msg_lower or "invalid api key" in msg_lower or "authentication" in msg_lower:
            return (
                "invalid_api_key",
                "Sarthi is temporarily unavailable. Please try again.",
                False,
            )
        if status in (500, 502, 503, 504):
            return (
                "upstream_unavailable",
                "Sarthi is temporarily unavailable. Please try again.",
                True,
            )
        return (
            "upstream_error",
            "Sarthi is temporarily unavailable. Please try again.",
            False,
        )
    logger.warning("OpenAI-compatible unexpected error: %s", _redact_secret(repr(exc), secret))
    return (
        "copilot_error",
        "Sarthi is temporarily unavailable. Please try again.",
        False,
    )


_CACHED_OPENAI_TOOLS_LEN: int = -1
_CACHED_OPENAI_TOOLS: Optional[List[Dict[str, Any]]] = None
_CACHED_TAVILY_OPENAI_TOOL: Optional[Dict[str, Any]] = None


def _get_tavily_openai_tool() -> Dict[str, Any]:
    global _CACHED_TAVILY_OPENAI_TOOL
    if _CACHED_TAVILY_OPENAI_TOOL is None:
        schema = dict(LiveWebSearchArgs.model_json_schema())
        schema.setdefault("type", "object")
        schema.setdefault("properties", {})
        _CACHED_TAVILY_OPENAI_TOOL = {
            "type": "function",
            "function": {
                "name": "live_web_search",
                "description": (
                    "Search recent real-world disaster news, flood/cyclone bulletins, and official updates on the web."
                ),
                "parameters": schema,
            },
        }
    return _CACHED_TAVILY_OPENAI_TOOL


def _get_openai_tools(include_tavily: bool = False) -> List[Dict[str, Any]]:
    """Build and cache OpenAI-format tool declarations for all registered read-only tools."""
    global _CACHED_OPENAI_TOOLS_LEN, _CACHED_OPENAI_TOOLS
    current_len = len(_TOOL_REGISTRY)
    if _CACHED_OPENAI_TOOLS is None or _CACHED_OPENAI_TOOLS_LEN != current_len:
        decls: List[Dict[str, Any]] = []
        for tool_spec in _TOOL_REGISTRY.values():
            schema = dict(tool_spec.args_model.model_json_schema())
            schema.setdefault("type", "object")
            schema.setdefault("properties", {})
            decls.append(
                {
                    "type": "function",
                    "function": {
                        "name": tool_spec.name,
                        "description": tool_spec.description,
                        "parameters": schema,
                    },
                }
            )
        _CACHED_OPENAI_TOOLS = decls
        _CACHED_OPENAI_TOOLS_LEN = current_len
    if include_tavily:
        return [*_CACHED_OPENAI_TOOLS, _get_tavily_openai_tool()]
    return _CACHED_OPENAI_TOOLS


def _normalize_tool_signature(tname: str, targs: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """Canonicalize tool arguments so equivalent default/repeated calls deduplicate cleanly."""
    canonical = dict(targs or {})
    if tname == "live_web_search":
        try:
            normalized = LiveWebSearchArgs(**canonical).model_dump()
            normalized["query"] = re.sub(r"\s+", " ", normalized["query"].strip()).lower()
            canonical = normalized
        except Exception:
            pass
    else:
        spec = _TOOL_REGISTRY.get(tname)
        if spec is not None:
            try:
                canonical = spec.args_model(**canonical).model_dump()
            except Exception:
                pass
    sig = f"{tname}:{json.dumps(canonical, sort_keys=True, default=str)}"
    return sig, canonical


def _extract_chunk_payload(chunk: Any) -> Tuple[str, List[Any], List[Any]]:
    """Extract non-thought text, raw candidate parts, and function calls without triggering SDK warnings."""
    parts: List[Any] = []
    calls: List[Any] = []
    text_pieces: List[str] = []
    candidates = getattr(chunk, "candidates", None) or []
    if candidates:
        content = getattr(candidates[0], "content", None)
        cparts = getattr(content, "parts", None) or []
        for pt in cparts:
            parts.append(pt)
            fc = getattr(pt, "function_call", None)
            if fc is not None:
                calls.append(fc)
            pt_text = getattr(pt, "text", None)
            if isinstance(pt_text, str) and pt_text and not getattr(pt, "thought", False):
                text_pieces.append(pt_text)
    if not calls:
        direct_calls = getattr(chunk, "function_calls", None) or []
        for fc in direct_calls:
            calls.append(fc)
    if not parts:
        raw_text = getattr(chunk, "text", None)
        if isinstance(raw_text, str) and raw_text:
            text_pieces.append(raw_text)
    return "".join(text_pieces), parts, calls


_WEB_GROUNDING_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:19\d{2}|20\d{2})\b|"
    r"\b(?:"
    r"latest|breaking|news|headlines?|today|this\s+year|last\s+year|"
    r"history|historical|annual|timeline|casualties|death\s+toll|"
    r"right\s+now|currently|recent\b|live\s+(?:update|news|alert|situation|disaster|cyclone|flood|report)s?|"
    r"recent\s+(?:alert|warning|disaster|cyclone|flood|landslide|news)s?|imd|ndma\s+alert|sdma|red\s+alert|orange\s+alert|cyclone\s+warning|"
    r"real[\s-]?world|outside\s+(?:the\s+)?(?:db|database|platform)|search\s+(?:the\s+)?(?:web|online|internet)|happening\s+now|"
    r"heatwave|wildfires?|landslides?\s+news|"
    r"(?:disaster|flood|cyclone|landslide|earthquake)\s+info(?:rmation)?"
    r")\b)"
)

_YEAR_RE = re.compile(r"\b(?:19\d{2}|20\d{2})\b")

_LIVE_WEATHER_OR_QUAKE_RE = re.compile(
    r"(?i)\b("
    r"weather|rain|rainfall|wind|temperature|humidity|forecast|open[\s-]?meteo|"
    r"earthquake|earthquakes|seismic|quake|tremor|aftershock|magnitude|usgs"
    r")\b"
)

_DB_PLATFORM_RE = re.compile(
    r"(?i)\b("
    r"disaster(?:\s+info(?:rmation)?)?|incident|incidents|settlement|settlements|isolated|route|routes|road|roads|bridge|hospital|hospitals|"
    r"shelter|shelters|rescue|team|teams|resource|resources|allocation|flood\s+(?:extent|polygon|impact)|"
    r"sar|satellite|scene|field\s+report|sitrep|situation\s+report|archive|sop|ndma\s+guideline|"
    r"priority|exposure|affected\s+population|relief360|demo|map|focus|zoom|layer|compare"
    r")\b"
)

_INTERNAL_ONLY_RE = re.compile(
    r"(?i)\b("
    r"settlement|isolated|route|road|hospital|shelter|rescue|team|resource|allocation|"
    r"flood\s+(?:extent|polygon|impact)|sar|satellite|scene|field\s+report|sitrep|"
    r"situation\s+report|priority|exposure|affected\s+population|map|focus|zoom|layer"
    r")\b"
)


def classify_hybrid_mode(
    message: str,
    ui_context: CopilotUIContext,
    *,
    has_attachments: bool = False,
    web_grounding_enabled: bool = True,
) -> Tuple[bool, bool]:
    """Return (use_function_tools, use_web_grounding) without mixing incompatible Gemini tools in one call."""
    q = (message or "").strip()
    is_live_mode = (ui_context.analysis_mode or "").strip().lower() == "live"
    if is_live_mode:
        wants_live_api = bool(_LIVE_WEATHER_OR_QUAKE_RE.search(q))
        wants_explicit_db = bool(
            re.search(
                r"(?i)\b(?:relief360|database|db\s+records?|settlement|isolated|rescue\s+route|shelter|hospital|sar\s+scene|sitrep)\b",
                q,
            )
        )
        use_fn = has_attachments or wants_live_api or wants_explicit_db
        wants_search = bool(web_grounding_enabled) and (
            not wants_live_api
            or bool(_WEB_GROUNDING_RE.search(q))
            or bool(re.search(r"(?i)\b(?:disaster|flood|cyclone|landslide|news|alert|info|situation|happening|update)\b", q))
        )
        return (use_fn, wants_search) if (use_fn or wants_search) else (True, False)

    wants_web = bool(web_grounding_enabled and _WEB_GROUNDING_RE.search(q))
    if not wants_web:
        return True, False

    wants_local_or_api = (
        has_attachments
        or bool(ui_context.selected_incident_id)
        or bool(_DB_PLATFORM_RE.search(q))
        or bool(_LIVE_WEATHER_OR_QUAKE_RE.search(q))
    )
    return wants_local_or_api, True


def _should_auto_enable_web_grounding(
    message: str,
    ui_context: CopilotUIContext,
    evidence: List[Dict[str, Any]],
    *,
    web_grounding_enabled: bool,
) -> bool:
    """Trigger Stage 2 web search if Stage 1 DB lookups lack matching records for an external/historical query."""
    if not web_grounding_enabled or not evidence:
        return False
    q = (message or "").strip()
    if ui_context.selected_incident_id or _INTERNAL_ONLY_RE.search(q) or _LIVE_WEATHER_OR_QUAKE_RE.search(q):
        return False

    year_matches = _YEAR_RE.findall(q)
    db_tools = {"get_incidents", "search_disaster_archive", "get_district_intelligence", "get_national_situation"}
    saw_db_tool = False
    has_relevant_db_hit = False

    for item in evidence:
        tname = item.get("tool")
        if tname not in db_tools:
            continue
        saw_db_tool = True
        res = item.get("result") or {}
        if not isinstance(res, dict):
            continue
        blob = json.dumps(res, default=str).lower()
        total = res.get("total")
        if isinstance(total, int) and total > 0:
            if year_matches and not all(y in blob for y in year_matches):
                continue
            has_relevant_db_hit = True
        elif res.get("items") or res.get("historical_incidents") or res.get("results"):
            if year_matches and not all(y in blob for y in year_matches):
                continue
            has_relevant_db_hit = True

    return saw_db_tool and not has_relevant_db_hit


def _sanitize_contents_for_web_search(
    base_contents: List[types.Content],
    gathered_evidence: List[Dict[str, Any]],
) -> List[types.Content]:
    """
    Build valid plain-text + media `contents` for Google Search grounding, stripping any
    Stage-1 `function_call` / `function_response` parts that would trigger API 400 errors.
    """
    web_contents: List[types.Content] = []
    for item in base_contents:
        role = getattr(item, "role", "user")
        kept_parts: List[types.Part] = []
        for pt in getattr(item, "parts", None) or []:
            if getattr(pt, "function_call", None) is not None or getattr(pt, "function_response", None) is not None:
                continue
            kept_parts.append(pt)
        if kept_parts:
            web_contents.append(types.Content(role=role, parts=kept_parts))

    if gathered_evidence:
        cleaned_evidence = sanitize_evidence_for_llm(gathered_evidence)
        web_contents.append(
            types.Content(
                role="user",
                parts=[
                    types.Part.from_text(
                        text=(
                            "VERIFIED SUPPORTING EVIDENCE:\n"
                            + json.dumps(cleaned_evidence, default=str)[:8000]
                            + "\n\nUse live search grounding NOW for real-world/historical/live updates not present "
                            "in local records. Summarize findings naturally with clear sections (citing demo scenarios only as Demo Data) "
                            "and NEVER output internal tool names, mode tags, or provider names."
                        )
                    )
                ],
            )
        )
    return web_contents


def _append_note_to_contents(
    contents: List[types.Content],
    note: Optional[str],
) -> List[types.Content]:
    """Attach synthesis instructions cleanly onto the latest user turn without double user messages."""
    if not note:
        return contents
    cloned = list(contents)
    if cloned and getattr(cloned[-1], "role", None) == "user":
        prev_parts = list(getattr(cloned[-1], "parts", None) or [])
        prev_parts.append(types.Part.from_text(text=f"\n\n{note}"))
        cloned[-1] = types.Content(role="user", parts=prev_parts)
    else:
        cloned.append(types.Content(role="user", parts=[types.Part.from_text(text=note)]))
    return cloned


def _extract_grounding_sources(chunk: Any) -> List[Dict[str, Any]]:
    sources: List[Dict[str, Any]] = []
    candidates = getattr(chunk, "candidates", None) or []
    for cand in candidates:
        gm = getattr(cand, "grounding_metadata", None)
        if not gm:
            continue
        for gchunk in getattr(gm, "grounding_chunks", None) or []:
            web = getattr(gchunk, "web", None)
            if not web:
                continue
            uri = str(getattr(web, "uri", None) or "").strip()
            if not uri.startswith(("https://", "http://")):
                continue
            domain = sanitize_untrusted_text(getattr(web, "domain", None), max_len=80)
            raw_title = getattr(web, "title", None) or domain or uri
            title = sanitize_untrusted_text(raw_title, max_len=140) or uri
            sources.append(
                {
                    "name": title,
                    "type": "LIVE WEB / SEARCH",
                    "url": uri,
                    "domain": domain,
                }
            )
    return sources


def _append_unique_source(
    sources: List[Dict[str, Any]],
    seen_keys: Set[Tuple[str, str]],
    item: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    key = (str(item.get("url") or ""), str(item.get("name") or ""))
    if key in seen_keys:
        return None
    seen_keys.add(key)
    sources.append(item)
    return item


def _build_client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key)


def _build_openai_client(api_key: str, base_url: str, timeout: float = 45.0) -> AsyncOpenAI:
    return AsyncOpenAI(api_key=api_key, base_url=base_url, timeout=timeout)


def _record_tool_execution_result(
    res: Dict[str, Any],
    state: Dict[str, Any],
    *,
    signature: Optional[str] = None,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Update shared run state for one tool execution result and build its SSE events."""
    events: List[Dict[str, Any]] = []
    tname = res["tool"]
    if tname not in state["tools_used_names"]:
        state["tools_used_names"].append(tname)
    state["tool_activity_log"].append(
        {
            "tool": tname,
            "status": res["status"],
            "cached": res["cached"],
            "duration_ms": res["duration_ms"],
            "summary": res["summary"],
        }
    )
    if res.get("is_ui_intent") and isinstance(res.get("result"), dict):
        action_obj = res["result"].get("action")
        if isinstance(action_obj, dict):
            state["map_actions"].append(action_obj)
            events.append({"event": "map_action", "data": action_obj})

    payload = res["result"] if isinstance(res["result"], dict) else {"value": res["result"]}
    if signature:
        state["last_tool_results"][signature] = payload

    if tname == "live_web_search":
        state["tavily_executed"] = True
        state["tavily_payload"] = payload
        if isinstance(payload.get("results"), list):
            for item in payload["results"]:
                if not isinstance(item, dict):
                    continue
                url = str(item.get("url") or "").strip()
                if not url.startswith(("https://", "http://")):
                    continue
                title = str(item.get("title") or url)
                domain = urlparse(url).netloc or None
                src_entry = _append_unique_source(
                    state["collected_sources"],
                    state["seen_source_keys"],
                    {
                        "name": title,
                        "type": payload.get("source_label", "LIVE WEB SEARCH"),
                        "url": url,
                        "domain": domain,
                    },
                )
                if src_entry:
                    events.append({"event": "sources", "data": {"sources": [src_entry]}})
    elif payload.get("source_url") and payload.get("provider"):
        src_entry = _append_unique_source(
            state["collected_sources"],
            state["seen_source_keys"],
            {
                "name": f"{payload['provider']} ({tname})",
                "type": payload.get("source_label", "LIVE WEB / API"),
                "url": str(payload["source_url"]),
                "domain": None,
            },
        )
        if src_entry:
            events.append({"event": "sources", "data": {"sources": [src_entry]}})

    if not res.get("is_ui_intent"):
        state["gathered_tool_evidence"].append({"tool": tname, "status": res["status"], "result": payload})

    events.append(
        {
            "event": "tool_result",
            "data": {
                "tool": tname,
                "status": res["status"],
                "cached": res["cached"],
                "duration_ms": res["duration_ms"],
                "summary": res["summary"],
            },
        }
    )
    return payload, events


class GeminiCopilotOrchestrator:
    """Async streaming orchestrator supporting NVIDIA Nemotron (OpenAI-compatible) and Google Gemini."""

    def __init__(
        self,
        settings: Optional[CopilotLLMSettings] = None,
        client_factory: Optional[Callable[[str], Any]] = None,
        session_factory: Optional[SessionFactory] = None,
        openai_client_factory: Optional[Callable[[str, str], Any]] = None,
    ):
        self.settings = settings or get_copilot_settings()
        self._client_factory = client_factory or _build_client
        self._openai_client_factory = openai_client_factory
        self._session_factory = session_factory

    def _build_contents(
        self,
        session_id: str,
        user_message: str,
        media_parts: Optional[List[types.Part]] = None,
    ) -> Tuple[List[types.Content], Optional[str]]:
        store = get_session_store()
        rec = store.get_or_create(session_id)
        contents: List[types.Content] = []
        for turn in list(rec.turns)[-self.settings.copilot_memory_turns :]:
            contents.append(
                types.Content(
                    role="user" if turn.role == "user" else "model",
                    parts=[types.Part.from_text(text=turn.text)],
                )
            )
        user_parts: List[types.Part] = list(media_parts or [])
        user_parts.append(types.Part.from_text(text=user_message))
        contents.append(types.Content(role="user", parts=user_parts))
        return contents, rec.last_incident_id

    def _build_openai_messages(
        self,
        session_id: str,
        user_message: str,
        system_instruction: str,
        *,
        extra_note: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        store = get_session_store()
        rec = store.get_or_create(session_id)
        messages: List[Dict[str, Any]] = [{"role": "system", "content": system_instruction}]
        for turn in list(rec.turns)[-self.settings.copilot_memory_turns :]:
            messages.append(
                {
                    "role": "user" if turn.role == "user" else "assistant",
                    "content": turn.text,
                }
            )
        final_user_text = f"{user_message}\n\n{extra_note}" if extra_note else user_message
        messages.append({"role": "user", "content": final_user_text})
        return messages

    async def _stream_openai_flow(
        self,
        *,
        session_id: str,
        effective_message: str,
        system_instruction: str,
        ui_context: CopilotUIContext,
        state: Dict[str, Any],
        is_disconnected: Optional[Callable[[], Any]],
        allow_gemini_fallback: bool,
        allow_web_handoff: bool,
        allow_tools_override: Optional[bool] = None,
        defer_text_streaming: bool = False,
        extra_note: Optional[str] = None,
    ) -> AsyncIterator[Dict[str, Any]]:
        cfg = self.settings
        factory = self._openai_client_factory or (
            lambda api_key, base_url: _build_openai_client(
                api_key,
                base_url,
                timeout=cfg.nvidia_timeout_seconds,
            )
        )
        oai_client = factory(cfg.nvidia_api_key, cfg.nvidia_base_url)

        prior_evidence = [
            ev
            for ev in state["gathered_tool_evidence"]
            if not (extra_note and ev.get("tool") == "live_web_search")
        ]
        evidence_prefix = ""
        if prior_evidence:
            evidence_prefix = (
                "VERIFIED SUPPORTING DATA:\n"
                + json.dumps(sanitize_evidence_for_llm(prior_evidence), default=str)[:6000]
            )
        combined_note = "\n\n".join(part for part in (evidence_prefix, extra_note) if part).strip() or None
        messages = self._build_openai_messages(
            session_id,
            effective_message,
            system_instruction,
            extra_note=combined_note,
        )
        allow_tools_global = True if allow_tools_override is None else bool(allow_tools_override)
        include_tavily_tool = is_tavily_configured(cfg) and not state["tavily_executed"] and not defer_text_streaming
        openai_tools = _get_openai_tools(include_tavily=include_tavily_tool) if allow_tools_global else []
        state["active_model"] = cfg.nvidia_model

        for round_idx in range(cfg.copilot_max_tool_rounds + 1):
            if is_disconnected and await _check_disconnected(is_disconnected):
                state["status"] = "cancelled"
                yield {"event": "cancelled", "data": {"reason": "client_disconnected"}}
                return

            allow_tools = allow_tools_global and (round_idx < cfg.copilot_max_tool_rounds)
            create_kwargs: Dict[str, Any] = {
                "model": cfg.nvidia_model,
                "messages": messages,
                "temperature": cfg.copilot_temperature,
                "stream": True,
            }
            if allow_tools and openai_tools:
                create_kwargs["tools"] = openai_tools
                create_kwargs["tool_choice"] = "auto"

            turn_text_chunks: List[str] = []
            tool_buffers: Dict[int, Dict[str, Any]] = {}
            stream_error: Optional[Tuple[str, str]] = None

            for attempt in range(cfg.gemini_max_retries + 1):
                try:
                    stream = await asyncio.wait_for(
                        oai_client.chat.completions.create(**create_kwargs),
                        timeout=cfg.nvidia_timeout_seconds,
                    )
                    async for chunk in stream:
                        if is_disconnected and await _check_disconnected(is_disconnected):
                            state["status"] = "cancelled"
                            yield {"event": "cancelled", "data": {"reason": "client_disconnected"}}
                            return
                        choices = getattr(chunk, "choices", None) or []
                        if not choices:
                            continue
                        delta = getattr(choices[0], "delta", None)
                        if delta is None:
                            continue

                        delta_content = getattr(delta, "content", None)
                        if isinstance(delta_content, str) and delta_content:
                            turn_text_chunks.append(delta_content)
                            if defer_text_streaming:
                                state["stage1_fallback_text"].append(delta_content)
                            else:
                                state["accumulated_text"].append(delta_content)
                                yield {"event": "token", "data": {"text": delta_content}}

                        delta_tcs = getattr(delta, "tool_calls", None) or []
                        for tc in delta_tcs:
                            idx = getattr(tc, "index", 0)
                            if idx is None:
                                idx = 0
                            buf = tool_buffers.setdefault(idx, {"id": None, "name": "", "args_parts": []})
                            tc_id = getattr(tc, "id", None)
                            if tc_id:
                                buf["id"] = str(tc_id)
                            fn = getattr(tc, "function", None)
                            if fn is not None:
                                fn_name = getattr(fn, "name", None)
                                if fn_name:
                                    buf["name"] += str(fn_name)
                                fn_args = getattr(fn, "arguments", None)
                                if isinstance(fn_args, dict):
                                    buf["args_parts"].append(json.dumps(fn_args))
                                elif isinstance(fn_args, str) and fn_args:
                                    buf["args_parts"].append(fn_args)
                    stream_error = None
                    break
                except Exception as exc:
                    err_code, err_msg, retryable = _classify_openai_error(exc, cfg.nvidia_api_key)
                    if retryable and attempt < cfg.gemini_max_retries and not turn_text_chunks and not tool_buffers:
                        await asyncio.sleep(0.5 * (2**attempt))
                        continue
                    logger.warning("OpenAI-compatible stream terminated with %s", err_code)
                    stream_error = (err_code, err_msg)
                    break

            if stream_error:
                if allow_gemini_fallback and not state["accumulated_text"]:
                    logger.info("Falling back to secondary Gemini orchestrator after %s", stream_error[0])
                    state["status"] = "fallback_gemini"
                    return
                state["status"] = "error"
                yield {"event": "error", "data": {"code": stream_error[0], "message": stream_error[1]}}
                return

            if not tool_buffers:
                break

            parsed_calls: List[Dict[str, Any]] = []
            for idx in sorted(tool_buffers.keys()):
                buf = tool_buffers[idx]
                parsed_calls.append(
                    {
                        "id": buf["id"] or f"call_r{round_idx}_{idx}",
                        "name": str(buf["name"] or "").strip(),
                        "raw_arguments": "".join(buf["args_parts"]).strip() or "{}",
                    }
                )

            assistant_text = "".join(turn_text_chunks)
            messages.append(
                {
                    "role": "assistant",
                    "content": assistant_text if assistant_text else None,
                    "tool_calls": [
                        {
                            "id": pc["id"],
                            "type": "function",
                            "function": {
                                "name": pc["name"],
                                "arguments": pc["raw_arguments"],
                            },
                        }
                        for pc in parsed_calls
                    ],
                }
            )

            pending_calls: List[Tuple[str, Dict[str, Any]]] = []
            pending_meta: List[Dict[str, Any]] = []
            ordered_tool_messages: List[Tuple[int, Dict[str, Any]]] = []

            for call_pos, pc in enumerate(parsed_calls):
                tname = pc["name"]
                raw_args = pc["raw_arguments"]
                try:
                    loaded = json.loads(raw_args) if raw_args else {}
                    targs = loaded if isinstance(loaded, dict) else {}
                except json.JSONDecodeError as exc:
                    ordered_tool_messages.append(
                        (
                            call_pos,
                            {
                                "role": "tool",
                                "tool_call_id": pc["id"],
                                "content": json.dumps(
                                    {"status": "error", "error": f"Malformed JSON arguments for {tname}: {exc}"}
                                ),
                            },
                        )
                    )
                    continue

                sig, canonical_args = _normalize_tool_signature(tname, targs)
                if sig in state["executed_signatures"]:
                    dup_payload: Dict[str, Any] = {
                        "status": "duplicate_skipped",
                        "note": (
                            "Identical read-only lookup already completed in this turn; "
                            "synthesize your answer directly from prior results without re-calling."
                        ),
                    }
                    if sig in state["last_tool_results"]:
                        dup_payload["prior_result"] = state["last_tool_results"][sig]
                    ordered_tool_messages.append(
                        (
                            call_pos,
                            {
                                "role": "tool",
                                "tool_call_id": pc["id"],
                                "content": json.dumps(dup_payload, default=str),
                            },
                        )
                    )
                    continue

                state["executed_signatures"].add(sig)
                pending_calls.append((tname, canonical_args))
                pending_meta.append({"pos": call_pos, "id": pc["id"], "sig": sig})
                spec = _TOOL_REGISTRY.get(tname)
                label = (
                    "Searching live disaster news..."
                    if tname == "live_web_search"
                    else (spec.status_label if spec else f"Running {tname}...")
                )
                yield {
                    "event": "tool_start",
                    "data": {
                        "tool": tname,
                        "label": label,
                        "round": round_idx + 1,
                    },
                }

            if pending_calls:
                results_by_idx = await execute_tools_parallel(
                    pending_calls,
                    session_factory=self._session_factory,
                    default_ttl=cfg.copilot_cache_ttl_seconds,
                    timeout_seconds=cfg.copilot_tool_timeout_seconds,
                    settings=cfg,
                )
                for meta, res in zip(pending_meta, results_by_idx):
                    payload, tool_events = _record_tool_execution_result(res, state, signature=meta["sig"])
                    for ev in tool_events:
                        yield ev
                    ordered_tool_messages.append(
                        (
                            meta["pos"],
                            {
                                "role": "tool",
                                "tool_call_id": meta["id"],
                                "content": json.dumps(payload, default=str),
                            },
                        )
                    )

            for _, tool_msg in sorted(ordered_tool_messages, key=lambda x: x[0]):
                messages.append(tool_msg)

            if (
                allow_web_handoff
                and not state["tavily_executed"]
                and not state["accumulated_text"]
                and _should_auto_enable_web_grounding(
                    effective_message,
                    ui_context,
                    state["gathered_tool_evidence"],
                    web_grounding_enabled=cfg.copilot_web_grounding_enabled,
                )
            ):
                state["status"] = "handoff_web_search"
                return

    async def _stream_tavily_web_search(
        self,
        *,
        query: str,
        state: Dict[str, Any],
        is_disconnected: Optional[Callable[[], Any]],
    ) -> AsyncIterator[Dict[str, Any]]:
        """Execute primary live_web_search via Tavily Search API with 120s cache and clean SSE drawer events."""
        if is_disconnected and await _check_disconnected(is_disconnected):
            state["status"] = "cancelled"
            yield {"event": "cancelled", "data": {"reason": "client_disconnected"}}
            return

        cfg = self.settings
        sig, canonical_args = _normalize_tool_signature("live_web_search", {"query": query, "max_results": 5})
        if sig in state["executed_signatures"]:
            return
        state["executed_signatures"].add(sig)

        yield {
            "event": "tool_start",
            "data": {
                "tool": "live_web_search",
                "label": "Checking latest disaster news...",
                "round": len(state["tool_activity_log"]) + 1,
            },
        }
        res = await execute_tool_call(
            "live_web_search",
            canonical_args,
            default_ttl=cfg.tavily_cache_ttl_seconds,
            timeout_seconds=cfg.tavily_timeout_seconds,
            settings=cfg,
        )
        _, tool_events = _record_tool_execution_result(res, state, signature=sig)
        for ev in tool_events:
            yield ev

    async def _stream_gemini_tools_flow(
        self,
        *,
        client: Any,
        contents: List[types.Content],
        system_instruction: str,
        effective_message: str,
        ui_context: CopilotUIContext,
        state: Dict[str, Any],
        is_disconnected: Optional[Callable[[], Any]],
        allow_nvidia_fallback: bool,
        allow_tools_override: Optional[bool] = None,
    ) -> AsyncIterator[Dict[str, Any]]:
        cfg = self.settings
        tools = get_gemini_tools()
        state["active_model"] = cfg.gemini_model
        use_web_grounding = bool(state["use_web_grounding"])
        allow_tools_global = True if allow_tools_override is None else bool(allow_tools_override)

        for round_idx in range(cfg.copilot_max_tool_rounds + 1):
            if is_disconnected and await _check_disconnected(is_disconnected):
                state["status"] = "cancelled"
                yield {"event": "cancelled", "data": {"reason": "client_disconnected"}}
                return

            allow_tools = allow_tools_global and (round_idx < cfg.copilot_max_tool_rounds)
            gen_config = types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=cfg.copilot_temperature,
                tools=tools if allow_tools else None,
            )

            turn_parts: List[Any] = []
            turn_calls: List[Any] = []
            turn_text_chunks: List[str] = []
            stream_error: Optional[Tuple[str, str]] = None

            for attempt in range(cfg.gemini_max_retries + 1):
                try:
                    stream = await asyncio.wait_for(
                        client.aio.models.generate_content_stream(
                            model=cfg.gemini_model,
                            contents=contents,
                            config=gen_config,
                        ),
                        timeout=cfg.gemini_timeout_seconds,
                    )
                    async for chunk in stream:
                        if is_disconnected and await _check_disconnected(is_disconnected):
                            state["status"] = "cancelled"
                            yield {"event": "cancelled", "data": {"reason": "client_disconnected"}}
                            return
                        delta, cparts, ccalls = _extract_chunk_payload(chunk)
                        if delta:
                            turn_text_chunks.append(delta)
                            if use_web_grounding:
                                state["stage1_fallback_text"].append(delta)
                            else:
                                state["accumulated_text"].append(delta)
                                yield {"event": "token", "data": {"text": delta}}
                        if cparts:
                            turn_parts.extend(cparts)
                        if ccalls:
                            turn_calls.extend(ccalls)
                    stream_error = None
                    break
                except Exception as exc:
                    err_code, err_msg, retryable = _classify_gemini_error(exc, cfg.gemini_api_key)
                    if retryable and attempt < cfg.gemini_max_retries and not turn_text_chunks:
                        await asyncio.sleep(0.6 * (2**attempt))
                        continue
                    logger.warning("Gemini stream terminated with %s", err_code)
                    stream_error = (err_code, err_msg)
                    break

            if stream_error:
                if allow_nvidia_fallback and not state["accumulated_text"] and not state["stage1_fallback_text"]:
                    logger.info("Falling back to NVIDIA Nemotron orchestrator after %s", stream_error[0])
                    state["status"] = "fallback_nvidia"
                    return
                state["status"] = "error"
                yield {"event": "error", "data": {"code": stream_error[0], "message": stream_error[1]}}
                return

            if not turn_calls:
                break

            if turn_parts:
                contents.append(types.Content(role="model", parts=turn_parts))
            else:
                contents.append(
                    types.Content(
                        role="model",
                        parts=[
                            types.Part.from_function_call(
                                name=getattr(fc, "name", ""),
                                args=dict(getattr(fc, "args", {}) or {}),
                            )
                            for fc in turn_calls
                        ],
                    )
                )

            pending_calls: List[Tuple[str, Dict[str, Any]]] = []
            pending_sigs: List[str] = []
            duplicate_responses: List[Tuple[str, Dict[str, Any]]] = []
            for fc in turn_calls:
                tname = str(getattr(fc, "name", "") or "")
                targs = dict(getattr(fc, "args", {}) or {})
                sig, canonical_args = _normalize_tool_signature(tname, targs)
                if sig in state["executed_signatures"]:
                    dup_payload: Dict[str, Any] = {
                        "status": "duplicate_skipped",
                        "note": "Identical read-only call already executed in this turn; reuse prior output without calling again.",
                    }
                    if sig in state["last_tool_results"]:
                        dup_payload["prior_result"] = state["last_tool_results"][sig]
                    duplicate_responses.append((tname, dup_payload))
                    continue
                state["executed_signatures"].add(sig)
                pending_calls.append((tname, canonical_args))
                pending_sigs.append(sig)
                spec = _TOOL_REGISTRY.get(tname)
                yield {
                    "event": "tool_start",
                    "data": {
                        "tool": tname,
                        "label": spec.status_label if spec else f"Running {tname}...",
                        "round": round_idx + 1,
                    },
                }

            results_by_idx: List[Dict[str, Any]] = []
            if pending_calls:
                results_by_idx = await execute_tools_parallel(
                    pending_calls,
                    session_factory=self._session_factory,
                    default_ttl=cfg.copilot_cache_ttl_seconds,
                    timeout_seconds=cfg.copilot_tool_timeout_seconds,
                    settings=cfg,
                )

            fn_response_parts: List[types.Part] = []
            for sig, res in zip(pending_sigs, results_by_idx):
                payload, tool_events = _record_tool_execution_result(res, state, signature=sig)
                for ev in tool_events:
                    yield ev
                fn_response_parts.append(types.Part.from_function_response(name=res["tool"], response=payload))

            for d_name, d_payload in duplicate_responses:
                fn_response_parts.append(types.Part.from_function_response(name=d_name, response=d_payload))

            contents.append(types.Content(role="user", parts=fn_response_parts))

            if (
                not use_web_grounding
                and not state["tavily_executed"]
                and _should_auto_enable_web_grounding(
                    effective_message,
                    ui_context,
                    state["gathered_tool_evidence"],
                    web_grounding_enabled=cfg.copilot_web_grounding_enabled,
                )
            ):
                state["use_web_grounding"] = True
                break

    async def _stream_gemini_web_grounding(
        self,
        *,
        client: Any,
        base_contents: List[types.Content],
        system_instruction: str,
        state: Dict[str, Any],
        is_disconnected: Optional[Callable[[], Any]],
        allow_nvidia_fallback: bool,
    ) -> AsyncIterator[Dict[str, Any]]:
        cfg = self.settings
        state["active_model"] = cfg.gemini_model

        if is_disconnected and await _check_disconnected(is_disconnected):
            state["status"] = "cancelled"
            yield {"event": "cancelled", "data": {"reason": "client_disconnected"}}
            return

        web_tool_start = time.perf_counter()
        yield {
            "event": "tool_start",
            "data": {
                "tool": "live_web_search",
                "label": "Searching live web disaster sources...",
                "round": len(state["tool_activity_log"]) + 1,
            },
        }

        web_contents = _sanitize_contents_for_web_search(base_contents, state["gathered_tool_evidence"])
        web_config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=cfg.copilot_temperature,
            tools=[types.Tool(google_search=types.GoogleSearch())],
        )

        web_sources_found: List[Dict[str, Any]] = []
        web_turn_chunks: List[str] = []
        web_error: Optional[Tuple[str, str]] = None

        for attempt in range(cfg.gemini_max_retries + 1):
            try:
                web_stream = await asyncio.wait_for(
                    client.aio.models.generate_content_stream(
                        model=cfg.gemini_model,
                        contents=web_contents,
                        config=web_config,
                    ),
                    timeout=cfg.gemini_timeout_seconds,
                )
                async for chunk in web_stream:
                    if is_disconnected and await _check_disconnected(is_disconnected):
                        state["status"] = "cancelled"
                        yield {"event": "cancelled", "data": {"reason": "client_disconnected"}}
                        return
                    delta, _, _ = _extract_chunk_payload(chunk)
                    if delta:
                        web_turn_chunks.append(delta)
                        state["accumulated_text"].append(delta)
                        yield {"event": "token", "data": {"text": delta}}
                    for wsrc in _extract_grounding_sources(chunk):
                        added = _append_unique_source(state["collected_sources"], state["seen_source_keys"], wsrc)
                        if added:
                            web_sources_found.append(added)
                            yield {"event": "sources", "data": {"sources": [added]}}
                web_error = None
                break
            except Exception as exc:
                err_code, err_msg, retryable = _classify_gemini_error(exc, cfg.gemini_api_key)
                if retryable and attempt < cfg.gemini_max_retries and not web_turn_chunks:
                    await asyncio.sleep(0.6 * (2**attempt))
                    continue
                logger.warning("Live web grounding terminated with %s", err_code)
                web_error = (err_code, err_msg)
                break

        web_ms = round((time.perf_counter() - web_tool_start) * 1000.0, 2)
        if "live_web_search" not in state["tools_used_names"]:
            state["tools_used_names"].append("live_web_search")

        if web_error:
            state["tool_activity_log"].append(
                {
                    "tool": "live_web_search",
                    "status": "error",
                    "cached": False,
                    "duration_ms": web_ms,
                    "summary": "live_web_search: unavailable",
                }
            )
            yield {
                "event": "tool_result",
                "data": {
                    "tool": "live_web_search",
                    "status": "error",
                    "cached": False,
                    "duration_ms": web_ms,
                    "summary": "live_web_search: unavailable",
                },
            }
            fallback_body = "".join(state["stage1_fallback_text"]).strip()
            if fallback_body:
                notice = f"\n\n{NEWS_UNAVAILABLE_REPLY}"
                rendered = fallback_body + notice
                state["accumulated_text"].append(rendered)
                yield {"event": "token", "data": {"text": rendered}}
            elif allow_nvidia_fallback and not state["accumulated_text"]:
                logger.info("Live web grounding unavailable (%s); falling back to NVIDIA Nemotron.", web_error[0])
                state["status"] = "fallback_nvidia"
                return
            elif state["gathered_tool_evidence"]:
                notice = NEWS_UNAVAILABLE_REPLY
                state["accumulated_text"].append(notice)
                yield {"event": "token", "data": {"text": notice}}
            else:
                state["status"] = "error"
                yield {"event": "error", "data": {"code": web_error[0], "message": web_error[1]}}
                return
        else:
            web_summary = f"live_web_search: {len(web_sources_found)} web source(s)"
            state["tool_activity_log"].append(
                {
                    "tool": "live_web_search",
                    "status": "ok",
                    "cached": False,
                    "duration_ms": web_ms,
                    "summary": web_summary,
                }
            )
            yield {
                "event": "tool_result",
                "data": {
                    "tool": "live_web_search",
                    "status": "ok",
                    "cached": False,
                    "duration_ms": web_ms,
                    "summary": web_summary,
                },
            }

    async def stream_chat(
        self,
        *,
        session_id: str,
        message: str,
        ui_context: CopilotUIContext,
        attachments: Optional[List[ValidatedAttachment]] = None,
        is_disconnected: Optional[Callable[[], Any]] = None,
    ) -> AsyncIterator[Dict[str, Any]]:
        cfg = self.settings
        has_nvidia = is_nvidia_configured(cfg)
        has_gemini = is_gemini_configured(cfg)
        if not has_nvidia and not has_gemini:
            logger.warning("Sarthi LLM credentials are not configured in environment.")
            yield {
                "event": "error",
                "data": {
                    "code": "missing_api_key",
                    "message": "Sarthi is temporarily unavailable. Please try again.",
                },
            }
            return

        effective_message = (message or "").strip()
        if not effective_message and attachments:
            effective_message = "Analyze the attached media in the context of active disaster intelligence."

        gemini_client: Any = None
        media_parts: List[types.Part] = []
        if attachments:
            if not has_gemini:
                logger.warning("Attachment analysis requested, but multimodal credentials are not configured.")
                yield {
                    "event": "error",
                    "data": {
                        "code": "missing_api_key",
                        "message": "Sarthi is temporarily unavailable for file attachments. Please try again.",
                    },
                }
                return

            gemini_client = self._client_factory(cfg.gemini_api_key)
            yield {
                "event": "status",
                "data": {
                    "stage": "uploading",
                    "session_id": session_id,
                    "message": f"Processing {len(attachments)} attached file(s)...",
                },
            }
            status_notes: List[str] = []

            async def _record_note(note: str) -> None:
                status_notes.append(note)

            try:
                media_parts = await build_multimodal_parts(
                    gemini_client,
                    attachments,
                    cfg,
                    status_cb=_record_note,
                )
                if status_notes:
                    yield {
                        "event": "status",
                        "data": {
                            "stage": "uploading",
                            "session_id": session_id,
                            "message": status_notes[-1],
                        },
                    }
            except AttachmentProcessingError as exc:
                logger.warning("Multimodal file processing failed: %s", exc)
                yield {
                    "event": "error",
                    "data": {
                        "code": "file_processing_error",
                        "message": "Sarthi could not process the attached file. Please verify the file and try again.",
                    },
                }
                return
            except Exception as exc:
                err_code, err_msg, _ = _classify_gemini_error(exc, cfg.gemini_api_key)
                yield {"event": "error", "data": {"code": err_code, "message": err_msg}}
                return

        contents, mem_incident_id = self._build_contents(session_id, effective_message, media_parts=media_parts)
        base_contents = list(contents)
        is_live_mode = (ui_context.analysis_mode or "").strip().lower() == "live"
        effective_inc = None if is_live_mode else (ui_context.selected_incident_id or mem_incident_id)
        system_instruction = build_compact_system_prompt(ui_context, memory_incident_id=mem_incident_id)
        use_function_tools, use_web_grounding = classify_hybrid_mode(
            effective_message,
            ui_context,
            has_attachments=bool(media_parts),
            web_grounding_enabled=cfg.copilot_web_grounding_enabled,
        )

        primary_provider = resolve_primary_provider(cfg)
        has_tavily = is_tavily_configured(cfg)
        should_try_nvidia_first = (
            primary_provider == "nvidia"
            and has_nvidia
            and not attachments
            and (has_tavily or not use_web_grounding or not has_gemini)
        )

        state: Dict[str, Any] = {
            "executed_signatures": set(),
            "last_tool_results": {},
            "tools_used_names": [],
            "tool_activity_log": [],
            "accumulated_text": [],
            "stage1_fallback_text": [],
            "map_actions": [],
            "collected_sources": [],
            "seen_source_keys": set(),
            "gathered_tool_evidence": [],
            "use_web_grounding": use_web_grounding,
            "tavily_executed": False,
            "tavily_payload": None,
            "status": "ok",
            "active_model": cfg.nvidia_model if should_try_nvidia_first else cfg.gemini_model,
        }
        total_start = time.perf_counter()

        yield {
            "event": "status",
            "data": {
                "stage": "thinking",
                "model": state["active_model"],
                "session_id": session_id,
                "message": "Analyzing disaster context...",
            },
        }

        tavily_note: Optional[str] = None
        if has_tavily and not attachments and state["use_web_grounding"]:
            async for ev in self._stream_tavily_web_search(
                query=effective_message,
                state=state,
                is_disconnected=is_disconnected,
            ):
                yield ev
            if state["status"] in ("cancelled", "error"):
                return
            state["use_web_grounding"] = False
            tavily_note = build_tavily_evidence_note(
                state.get("tavily_payload"),
                has_other_tools=use_function_tools,
            )

        if should_try_nvidia_first:
            async for ev in self._stream_openai_flow(
                session_id=session_id,
                effective_message=effective_message,
                system_instruction=system_instruction,
                ui_context=ui_context,
                state=state,
                is_disconnected=is_disconnected,
                allow_gemini_fallback=has_gemini,
                allow_web_handoff=(has_tavily or has_gemini) and not state["tavily_executed"],
                allow_tools_override=use_function_tools,
                extra_note=tavily_note,
            ):
                yield ev

            if state["status"] in ("cancelled", "error"):
                return

            if state["status"] == "handoff_web_search":
                state["status"] = "ok"
                if has_tavily and not state["tavily_executed"]:
                    async for ev in self._stream_tavily_web_search(
                        query=effective_message,
                        state=state,
                        is_disconnected=is_disconnected,
                    ):
                        yield ev
                    if state["status"] in ("cancelled", "error"):
                        return
                    handoff_note = build_tavily_evidence_note(
                        state.get("tavily_payload"),
                        has_other_tools=bool(state["gathered_tool_evidence"]),
                    )
                    async for ev in self._stream_openai_flow(
                        session_id=session_id,
                        effective_message=effective_message,
                        system_instruction=system_instruction,
                        ui_context=ui_context,
                        state=state,
                        is_disconnected=is_disconnected,
                        allow_gemini_fallback=has_gemini,
                        allow_web_handoff=False,
                        allow_tools_override=False,
                        extra_note=handoff_note,
                    ):
                        yield ev
                    if state["status"] in ("cancelled", "error"):
                        return
                    if state["status"] == "fallback_gemini":
                        state["status"] = "ok"
                        if gemini_client is None:
                            gemini_client = self._client_factory(cfg.gemini_api_key)
                        async for ev in self._stream_gemini_tools_flow(
                            client=gemini_client,
                            contents=_append_note_to_contents(base_contents, handoff_note),
                            system_instruction=system_instruction,
                            effective_message=effective_message,
                            ui_context=ui_context,
                            state=state,
                            is_disconnected=is_disconnected,
                            allow_nvidia_fallback=False,
                            allow_tools_override=False,
                        ):
                            yield ev
                        if state["status"] in ("cancelled", "error"):
                            return
                else:
                    if gemini_client is None:
                        gemini_client = self._client_factory(cfg.gemini_api_key)
                    async for ev in self._stream_gemini_web_grounding(
                        client=gemini_client,
                        base_contents=base_contents,
                        system_instruction=system_instruction,
                        state=state,
                        is_disconnected=is_disconnected,
                        allow_nvidia_fallback=has_nvidia and not attachments,
                    ):
                        yield ev
                    if state["status"] in ("cancelled", "error"):
                        return
                    if state["status"] == "fallback_nvidia":
                        state["status"] = "ok"
                        fallback_note = build_tavily_evidence_note(
                            {"status": "error", "results": []},
                            has_other_tools=bool(state["gathered_tool_evidence"]),
                        )
                        async for ev in self._stream_openai_flow(
                            session_id=session_id,
                            effective_message=effective_message,
                            system_instruction=system_instruction,
                            ui_context=ui_context,
                            state=state,
                            is_disconnected=is_disconnected,
                            allow_gemini_fallback=False,
                            allow_web_handoff=False,
                            allow_tools_override=False,
                            extra_note=fallback_note,
                        ):
                            yield ev
                        if state["status"] in ("cancelled", "error"):
                            return

            elif state["status"] == "fallback_gemini":
                state["status"] = "ok"
                if not state["tavily_executed"]:
                    state["executed_signatures"].clear()
                if gemini_client is None:
                    gemini_client = self._client_factory(cfg.gemini_api_key)
                gem_contents = _append_note_to_contents(contents, tavily_note)
                if use_function_tools or state["tavily_executed"]:
                    async for ev in self._stream_gemini_tools_flow(
                        client=gemini_client,
                        contents=gem_contents,
                        system_instruction=system_instruction,
                        effective_message=effective_message,
                        ui_context=ui_context,
                        state=state,
                        is_disconnected=is_disconnected,
                        allow_nvidia_fallback=False,
                        allow_tools_override=use_function_tools,
                    ):
                        yield ev
                    if state["status"] in ("cancelled", "error"):
                        return
                if not has_tavily and state["use_web_grounding"]:
                    async for ev in self._stream_gemini_web_grounding(
                        client=gemini_client,
                        base_contents=base_contents,
                        system_instruction=system_instruction,
                        state=state,
                        is_disconnected=is_disconnected,
                        allow_nvidia_fallback=False,
                    ):
                        yield ev
                    if state["status"] in ("cancelled", "error"):
                        return
        else:
            if gemini_client is None:
                gemini_client = self._client_factory(cfg.gemini_api_key)
            can_fallback_to_nvidia = (
                primary_provider == "nvidia" and has_nvidia and not attachments
            )
            gem_contents = _append_note_to_contents(contents, tavily_note)
            if use_function_tools or (has_tavily and state["tavily_executed"]):
                async for ev in self._stream_gemini_tools_flow(
                    client=gemini_client,
                    contents=gem_contents,
                    system_instruction=system_instruction,
                    effective_message=effective_message,
                    ui_context=ui_context,
                    state=state,
                    is_disconnected=is_disconnected,
                    allow_nvidia_fallback=can_fallback_to_nvidia,
                    allow_tools_override=use_function_tools,
                ):
                    yield ev
                if state["status"] in ("cancelled", "error"):
                    return

            if state["status"] == "fallback_nvidia":
                state["status"] = "ok"
                fb_note = tavily_note or build_tavily_evidence_note(
                    {"status": "error", "results": []},
                    has_other_tools=bool(state["gathered_tool_evidence"]),
                )
                async for ev in self._stream_openai_flow(
                    session_id=session_id,
                    effective_message=effective_message,
                    system_instruction=system_instruction,
                    ui_context=ui_context,
                    state=state,
                    is_disconnected=is_disconnected,
                    allow_gemini_fallback=False,
                    allow_web_handoff=False,
                    allow_tools_override=use_function_tools,
                    extra_note=fb_note,
                ):
                    yield ev
                if state["status"] in ("cancelled", "error"):
                    return
            elif has_tavily and state["use_web_grounding"] and not state["tavily_executed"]:
                async for ev in self._stream_tavily_web_search(
                    query=effective_message,
                    state=state,
                    is_disconnected=is_disconnected,
                ):
                    yield ev
                if state["status"] in ("cancelled", "error"):
                    return
                handoff_note = build_tavily_evidence_note(
                    state.get("tavily_payload"),
                    has_other_tools=bool(state["gathered_tool_evidence"]),
                )
                async for ev in self._stream_gemini_tools_flow(
                    client=gemini_client,
                    contents=_append_note_to_contents(base_contents, handoff_note),
                    system_instruction=system_instruction,
                    effective_message=effective_message,
                    ui_context=ui_context,
                    state=state,
                    is_disconnected=is_disconnected,
                    allow_nvidia_fallback=can_fallback_to_nvidia,
                    allow_tools_override=False,
                ):
                    yield ev
                if state["status"] in ("cancelled", "error"):
                    return
                if state["status"] == "fallback_nvidia":
                    state["status"] = "ok"
                    async for ev in self._stream_openai_flow(
                        session_id=session_id,
                        effective_message=effective_message,
                        system_instruction=system_instruction,
                        ui_context=ui_context,
                        state=state,
                        is_disconnected=is_disconnected,
                        allow_gemini_fallback=False,
                        allow_web_handoff=False,
                        allow_tools_override=False,
                        extra_note=handoff_note,
                    ):
                        yield ev
                    if state["status"] in ("cancelled", "error"):
                        return
            elif not has_tavily and state["use_web_grounding"]:
                async for ev in self._stream_gemini_web_grounding(
                    client=gemini_client,
                    base_contents=base_contents,
                    system_instruction=system_instruction,
                    state=state,
                    is_disconnected=is_disconnected,
                    allow_nvidia_fallback=can_fallback_to_nvidia,
                ):
                    yield ev
                if state["status"] in ("cancelled", "error"):
                    return
                if state["status"] == "fallback_nvidia":
                    state["status"] = "ok"
                    fb_note = build_tavily_evidence_note(
                        {"status": "error", "results": []},
                        has_other_tools=bool(state["gathered_tool_evidence"]),
                    )
                    async for ev in self._stream_openai_flow(
                        session_id=session_id,
                        effective_message=effective_message,
                        system_instruction=system_instruction,
                        ui_context=ui_context,
                        state=state,
                        is_disconnected=is_disconnected,
                        allow_gemini_fallback=False,
                        allow_web_handoff=False,
                        allow_tools_override=False,
                        extra_note=fb_note,
                    ):
                        yield ev
                    if state["status"] in ("cancelled", "error"):
                        return

        final_answer = "".join(state["accumulated_text"]).strip()
        if final_answer:
            store = get_session_store()
            user_memory_text = (
                f"{effective_message}\n[Attached: {', '.join(a.filename for a in attachments)}]"
                if attachments
                else effective_message
            )
            store.append_turn(session_id, "user", user_memory_text, incident_id=effective_inc)
            store.append_turn(
                session_id,
                "model",
                final_answer,
                incident_id=effective_inc,
                tools_used=state["tools_used_names"],
            )

        yield {
            "event": "done",
            "data": {
                "session_id": session_id,
                "model": state["active_model"],
                "answer": final_answer,
                "tools_used": state["tools_used_names"],
                "tool_activity": state["tool_activity_log"],
                "sources": state["collected_sources"],
                "map_actions": state["map_actions"],
                "duration_ms": round((time.perf_counter() - total_start) * 1000.0, 2),
                "context_incident_id": effective_inc,
            },
        }


async def _check_disconnected(fn: Callable[[], Any]) -> bool:
    try:
        res = fn()
        if asyncio.iscoroutine(res):
            return bool(await res)
        return bool(res)
    except Exception:
        return False
