import asyncio
import json
import logging
import re
import time
from typing import Any, AsyncIterator, Callable, Dict, List, Optional, Set, Tuple
from google import genai
from google.genai import errors as genai_errors, types

from copilot_llm.config import CopilotLLMSettings, get_copilot_settings, is_gemini_configured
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
from copilot_llm.tool_registry import (
    SessionFactory,
    _TOOL_REGISTRY,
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
        web_contents.append(
            types.Content(
                role="user",
                parts=[
                    types.Part.from_text(
                        text=(
                            "VERIFIED STEP-A RELIEF360 DB / LIVE API TOOL EVIDENCE:\n"
                            + json.dumps(gathered_evidence, default=str)[:8000]
                            + "\n\nUse Google Search grounding NOW for real-world/historical/live information not present "
                            "in RELIEF360 DB. Output clear separated sections: "
                            "**LIVE WEB / SEARCH** (with source titles/URLs), **LIVE WEB / API** (if weather/seismic telemetry was fetched), "
                            "and **RELIEF360 DB** / **RELIEF360 DB (DEMO DATA)** summarizing local records cleanly without stopping at test data."
                        )
                    )
                ],
            )
        )
    return web_contents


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


class GeminiCopilotOrchestrator:
    """Async streaming Google Gemini orchestrator with parallel read-only tool calling."""

    def __init__(
        self,
        settings: Optional[CopilotLLMSettings] = None,
        client_factory: Optional[Callable[[str], Any]] = None,
        session_factory: Optional[SessionFactory] = None,
    ):
        self.settings = settings or get_copilot_settings()
        self._client_factory = client_factory or _build_client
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
        if not is_gemini_configured(cfg):
            logger.warning("Sarthi LLM credentials are not configured in environment.")
            yield {
                "event": "error",
                "data": {
                    "code": "missing_api_key",
                    "message": "Sarthi is temporarily unavailable. Please try again.",
                },
            }
            return

        client = self._client_factory(cfg.gemini_api_key)

        effective_message = (message or "").strip()
        if not effective_message and attachments:
            effective_message = "Analyze the attached media in the context of active disaster intelligence."

        media_parts: List[types.Part] = []
        if attachments:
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
                    client,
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
        effective_inc = ui_context.selected_incident_id or mem_incident_id
        system_instruction = build_compact_system_prompt(ui_context, memory_incident_id=mem_incident_id)
        use_function_tools, use_web_grounding = classify_hybrid_mode(
            effective_message,
            ui_context,
            has_attachments=bool(media_parts),
            web_grounding_enabled=cfg.copilot_web_grounding_enabled,
        )
        tools = get_gemini_tools()

        executed_signatures: Set[str] = set()
        tools_used_names: List[str] = []
        tool_activity_log: List[Dict[str, Any]] = []
        accumulated_text: List[str] = []
        stage1_fallback_text: List[str] = []
        map_actions: List[Dict[str, Any]] = []
        collected_sources: List[Dict[str, Any]] = []
        seen_source_keys: Set[Tuple[str, str]] = set()
        gathered_tool_evidence: List[Dict[str, Any]] = []
        total_start = time.perf_counter()

        yield {
            "event": "status",
            "data": {
                "stage": "thinking",
                "model": cfg.gemini_model,
                "session_id": session_id,
                "message": "Analyzing disaster context...",
            },
        }

        if use_function_tools:
            for round_idx in range(cfg.copilot_max_tool_rounds + 1):
                if is_disconnected and await _check_disconnected(is_disconnected):
                    yield {"event": "cancelled", "data": {"reason": "client_disconnected"}}
                    return

                allow_tools = round_idx < cfg.copilot_max_tool_rounds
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
                                yield {"event": "cancelled", "data": {"reason": "client_disconnected"}}
                                return
                            delta, cparts, ccalls = _extract_chunk_payload(chunk)
                            if delta:
                                turn_text_chunks.append(delta)
                                if use_web_grounding:
                                    stage1_fallback_text.append(delta)
                                else:
                                    accumulated_text.append(delta)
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
                    yield {"event": "error", "data": {"code": stream_error[0], "message": stream_error[1]}}
                    return

                if not turn_calls:
                    break

                # Append model turn preserving native parts / thought signatures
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

                # Deduplicate identical tool invocations within the same user turn
                pending_calls: List[Tuple[str, Dict[str, Any]]] = []
                duplicate_responses: List[Tuple[str, Dict[str, Any]]] = []
                for fc in turn_calls:
                    tname = str(getattr(fc, "name", "") or "")
                    targs = dict(getattr(fc, "args", {}) or {})
                    sig = f"{tname}:{json.dumps(targs, sort_keys=True, default=str)}"
                    if sig in executed_signatures:
                        duplicate_responses.append(
                            (
                                tname,
                                {
                                    "status": "duplicate_skipped",
                                    "note": "Identical read-only call already executed in this turn; reuse prior output.",
                                },
                            )
                        )
                        continue
                    executed_signatures.add(sig)
                    pending_calls.append((tname, targs))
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
                    )

                fn_response_parts: List[types.Part] = []
                for res in results_by_idx:
                    tname = res["tool"]
                    if tname not in tools_used_names:
                        tools_used_names.append(tname)
                    tool_activity_log.append(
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
                            map_actions.append(action_obj)
                            yield {"event": "map_action", "data": action_obj}

                    payload = res["result"] if isinstance(res["result"], dict) else {"value": res["result"]}
                    if payload.get("source_url") and payload.get("provider"):
                        src_entry = _append_unique_source(
                            collected_sources,
                            seen_source_keys,
                            {
                                "name": f"{payload['provider']} ({tname})",
                                "type": payload.get("source_label", "LIVE WEB / API"),
                                "url": str(payload["source_url"]),
                                "domain": None,
                            },
                        )
                        if src_entry:
                            yield {"event": "sources", "data": {"sources": [src_entry]}}

                    if not res.get("is_ui_intent"):
                        gathered_tool_evidence.append({"tool": tname, "status": res["status"], "result": payload})

                    yield {
                        "event": "tool_result",
                        "data": {
                            "tool": tname,
                            "status": res["status"],
                            "cached": res["cached"],
                            "duration_ms": res["duration_ms"],
                            "summary": res["summary"],
                        },
                    }
                    fn_response_parts.append(types.Part.from_function_response(name=tname, response=payload))

                for d_name, d_payload in duplicate_responses:
                    fn_response_parts.append(types.Part.from_function_response(name=d_name, response=d_payload))

                contents.append(types.Content(role="user", parts=fn_response_parts))

                if not use_web_grounding and _should_auto_enable_web_grounding(
                    effective_message,
                    ui_context,
                    gathered_tool_evidence,
                    web_grounding_enabled=cfg.copilot_web_grounding_enabled,
                ):
                    use_web_grounding = True
                    break

        if use_web_grounding:
            if is_disconnected and await _check_disconnected(is_disconnected):
                yield {"event": "cancelled", "data": {"reason": "client_disconnected"}}
                return

            web_tool_start = time.perf_counter()
            yield {
                "event": "tool_start",
                "data": {
                    "tool": "live_web_search",
                    "label": "Searching live web disaster sources...",
                    "round": len(tool_activity_log) + 1,
                },
            }

            web_contents = _sanitize_contents_for_web_search(base_contents, gathered_tool_evidence)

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
                            yield {"event": "cancelled", "data": {"reason": "client_disconnected"}}
                            return
                        delta, _, _ = _extract_chunk_payload(chunk)
                        if delta:
                            web_turn_chunks.append(delta)
                            accumulated_text.append(delta)
                            yield {"event": "token", "data": {"text": delta}}
                        for wsrc in _extract_grounding_sources(chunk):
                            added = _append_unique_source(collected_sources, seen_source_keys, wsrc)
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
            if "live_web_search" not in tools_used_names:
                tools_used_names.append("live_web_search")

            if web_error:
                tool_activity_log.append(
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
                fallback_body = "".join(stage1_fallback_text).strip()
                if fallback_body or gathered_tool_evidence:
                    notice = (
                        "\n\n> **LIVE WEB / SEARCH:** Live web search is temporarily unavailable "
                        "(upstream demand or quota limit). Showing verified `RELIEF360 DB` and `LIVE WEB / API` tool findings above."
                    )
                    rendered = (fallback_body + notice) if fallback_body else notice.strip()
                    accumulated_text.append(rendered)
                    yield {"event": "token", "data": {"text": rendered}}
                else:
                    yield {"event": "error", "data": {"code": web_error[0], "message": web_error[1]}}
                    return
            else:
                web_summary = f"live_web_search: {len(web_sources_found)} web source(s)"
                tool_activity_log.append(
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

        final_answer = "".join(accumulated_text).strip()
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
                tools_used=tools_used_names,
            )

        yield {
            "event": "done",
            "data": {
                "session_id": session_id,
                "model": cfg.gemini_model,
                "answer": final_answer,
                "tools_used": tools_used_names,
                "tool_activity": tool_activity_log,
                "sources": collected_sources,
                "map_actions": map_actions,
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
