import asyncio
import json
import logging
import re
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from urllib.parse import urlparse
from google import genai
from google.genai import errors as genai_errors
from openai import (
    APIConnectionError,
    APIError as OpenAIAPIError,
    APITimeoutError,
    AsyncOpenAI,
)

from copilot_llm.context_manager import CopilotUIContext, sanitize_untrusted_text
from copilot_llm.tool_registry import LiveWebSearchArgs, _TOOL_REGISTRY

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


_CASUAL_GREETING_RE = re.compile(
    r"(?is)^\s*(?:"
    r"hi+|hello+|hey+|hlo|namaste|namaskar|greetings|good\s+(?:morning|afternoon|evening|night)|"
    r"how\s+are\s+you|who\s+are\s+you|what\s+can\s+you\s+do|"
    r"thanks|thank\s+you|thx|ok|okay|cool|great|bye|goodbye"
    r")(?:\s+sarthi)?[\s!?.]*$"
)

_EXPLICIT_WEB_NEWS_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:19\d{2}|20\d{2})\b|"
    r"\b(?:"
    r"latest\s+(?:news|update|updates|alert|alerts|warning|bulletin)|breaking(?:\s+news)?|headlines?|"
    r"search\s+(?:the\s+)?(?:web|online|internet)|web\s+search|live\s+(?:news|update|updates)|"
    r"recent\s+(?:news|headlines?|updates?)|outside\s+(?:the\s+)?(?:db|database|platform)"
    r")\b)"
)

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

    if not has_attachments and _CASUAL_GREETING_RE.match(q):
        return False, False

    if has_attachments:
        wants_explicit_news = bool(web_grounding_enabled and _EXPLICIT_WEB_NEWS_RE.search(q))
        wants_attachment_tools = (
            bool(ui_context.selected_incident_id)
            or bool(_DB_PLATFORM_RE.search(q))
            or bool(_LIVE_WEATHER_OR_QUAKE_RE.search(q))
        )
        return wants_attachment_tools, wants_explicit_news

    is_live_mode = (ui_context.analysis_mode or "").strip().lower() == "live"
    if is_live_mode:
        wants_live_api = bool(_LIVE_WEATHER_OR_QUAKE_RE.search(q))
        wants_explicit_db = bool(
            re.search(
                r"(?i)\b(?:relief360|database|db\s+records?|settlement|isolated|rescue\s+route|shelter|hospital|sar\s+scene|sitrep)\b",
                q,
            )
        )
        use_fn = wants_live_api or wants_explicit_db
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
        bool(ui_context.selected_incident_id)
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


def _build_client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key)


def _build_openai_client(api_key: str, base_url: str, timeout: float = 45.0) -> AsyncOpenAI:
    return AsyncOpenAI(api_key=api_key, base_url=base_url, timeout=timeout)


async def _check_disconnected(fn: Callable[[], Any]) -> bool:
    try:
        res = fn()
        if asyncio.iscoroutine(res):
            return bool(await res)
        return bool(res)
    except Exception:
        return False
