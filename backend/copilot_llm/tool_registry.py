import asyncio
from datetime import datetime
import time
from typing import Any, Awaitable, Dict, List, Optional, Tuple
import httpx  # noqa: F401 — kept on barrel for monkeypatching in tests
from pydantic import BaseModel, ValidationError

from copilot_llm.cache import AsyncTTLCache, get_tool_cache
from copilot_llm.config import CopilotLLMSettings
import copilot_llm.tools_db  # noqa: F401 — register core DB/route/resource tools
import copilot_llm.tools_live  # noqa: F401 — register live weather/seismic tools
import copilot_llm.tools_sentinel  # noqa: F401 — register sentinel/archive/sitrep/map tools
from copilot_llm.tool_schemas import (  # noqa: F401 — backward-compatible barrel exports
    AffectedInfraArgs,
    ArchiveSearchArgs,
    CalculateRoutesArgs,
    DistrictIntelligenceArgs,
    FieldReportsArgs,
    GetIncidentsArgs,
    IncidentScopedArgs,
    LiveEarthquakesArgs,
    LiveWeatherArgs,
    LiveWebSearchArgs,
    MapContextArgs,
    NationalSituationArgs,
    RegisteredTool,
    ResourceAvailabilityArgs,
    SessionFactory,
    SitrepArgs,
    _ReadOnlySessionCtx,
    _TOOL_REGISTRY,
    _forbid_write,
    get_gemini_tools,
    list_registered_tools,
    register_tool,
)
from copilot_llm.tools_web_search import (  # noqa: F401 — backward-compatible barrel exports
    _fetch_tavily_with_cache,
    search_live_web_tavily,
)


def _json_safe(obj: Any) -> Any:
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, BaseModel):
        return _json_safe(obj.model_dump())
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_json_safe(v) for v in obj]
    return obj


def _annotate_source_label(name: str, payload: Any, is_ui_intent: bool) -> Any:
    if is_ui_intent or not isinstance(payload, dict) or "source_label" in payload:
        return payload
    is_demo = bool(payload.get("is_demo"))
    if not is_demo and isinstance(payload.get("items"), list):
        is_demo = any(isinstance(it, dict) and it.get("is_demo") for it in payload["items"])
    if not is_demo and isinstance(payload.get("incident"), dict):
        is_demo = bool(payload["incident"].get("is_demo"))
    out = dict(payload)
    out["source_label"] = "RELIEF360 DB (DEMO DATA)" if is_demo else "RELIEF360 DB"
    return out


def _summarize_result(name: str, payload: Dict[str, Any]) -> str:
    if payload.get("status") in ("error", "unavailable"):
        return f"{name}: unavailable"
    if name == "live_web_search":
        return f"live_web_search: {payload.get('total', 0)} result(s)"
    if name == "get_live_weather":
        loc = (payload.get("location") or {}).get("name") or "target"
        temp = (payload.get("current") or {}).get("temperature_c")
        rain = (payload.get("forecast_24h") or {}).get("total_rainfall_mm")
        return f"get_live_weather: {loc} {temp}°C, 24h rain {rain}mm (LIVE API)"
    if name == "get_live_earthquakes":
        region = payload.get("region") or "region"
        return f"get_live_earthquakes: {payload.get('total', 0)} event(s) in {region} (LIVE API)"
    if "total" in payload:
        return f"{name}: {payload['total']} record(s)"
    if "isolated_count" in payload:
        return f"{name}: {payload['isolated_count']} isolated / {payload.get('total_settlements', 0)} settlements"
    if "total_routes" in payload:
        return f"{name}: {payload['total_routes']} route(s)"
    if "scenes_count" in payload:
        return f"{name}: {payload['scenes_count']} scene(s)"
    return f"{name}: ok"


async def execute_tool_call(
    name: str,
    raw_args: Optional[Dict[str, Any]],
    *,
    session_factory: Optional[SessionFactory] = None,
    cache: Optional[AsyncTTLCache] = None,
    default_ttl: float = 45.0,
    timeout_seconds: float = 10.0,
    settings: Optional[CopilotLLMSettings] = None,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    if name == "live_web_search":
        try:
            validated = LiveWebSearchArgs(**(raw_args or {})).model_dump()
        except ValidationError as exc:
            return {
                "tool": name,
                "status": "error",
                "cached": False,
                "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "result": {"status": "error", "error": f"Invalid arguments: {exc.errors()[0]['msg']}"},
                "summary": "live_web_search: invalid args",
                "is_ui_intent": False,
            }
        safe_result, cached = await _fetch_tavily_with_cache(
            validated["query"],
            max_results=validated["max_results"],
            settings=settings,
            cache=cache,
        )
        inner_status = safe_result.get("status")
        return {
            "tool": name,
            "status": "error" if inner_status in ("error", "unconfigured") else "ok",
            "cached": cached,
            "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "result": safe_result,
            "summary": _summarize_result(name, safe_result),
            "is_ui_intent": False,
        }

    spec = _TOOL_REGISTRY.get(name)
    if not spec:
        return {
            "tool": name,
            "status": "error",
            "cached": False,
            "duration_ms": 0.0,
            "result": {"status": "error", "error": f"Unknown read-only tool '{name}'."},
            "summary": f"{name}: unknown tool",
            "is_ui_intent": False,
        }

    try:
        validated = spec.args_model(**(raw_args or {})).model_dump()
    except ValidationError as exc:
        return {
            "tool": name,
            "status": "error",
            "cached": False,
            "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "result": {"status": "error", "error": f"Invalid arguments: {exc.errors()[0]['msg']}"},
            "summary": f"{name}: invalid args",
            "is_ui_intent": spec.is_ui_intent,
        }

    active_cache = cache or get_tool_cache()
    ttl = default_ttl if spec.cache_ttl is None else spec.cache_ttl
    cache_key = active_cache.build_key(name, validated)
    if ttl > 0:
        hit, cached_val = await active_cache.get(cache_key)
        if hit:
            return {
                "tool": name,
                "status": "ok",
                "cached": True,
                "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "result": cached_val,
                "summary": _summarize_result(name, cached_val),
                "is_ui_intent": spec.is_ui_intent,
            }

    try:
        if spec.is_async:
            coro = spec.handler(validated, session_factory)
            result = await asyncio.wait_for(coro, timeout=timeout_seconds)
        else:
            result = await asyncio.wait_for(
                asyncio.to_thread(spec.handler, validated, session_factory),
                timeout=timeout_seconds,
            )
    except asyncio.TimeoutError:
        return {
            "tool": name,
            "status": "timeout",
            "cached": False,
            "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "result": {"status": "timeout", "error": f"Tool '{name}' exceeded {timeout_seconds:.1f}s timeout."},
            "summary": f"{name}: timed out",
            "is_ui_intent": spec.is_ui_intent,
        }
    except Exception as exc:
        return {
            "tool": name,
            "status": "error",
            "cached": False,
            "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "result": {"status": "error", "error": f"Read-only tool failure: {type(exc).__name__}"},
            "summary": f"{name}: error",
            "is_ui_intent": spec.is_ui_intent,
        }

    safe_result = _annotate_source_label(name, _json_safe(result), spec.is_ui_intent)
    inner_status = safe_result.get("status") if isinstance(safe_result, dict) else None
    is_inner_error = inner_status == "error"
    if ttl > 0 and isinstance(safe_result, dict) and inner_status not in ("error", "unavailable"):
        await active_cache.set(cache_key, safe_result, ttl=ttl)

    return {
        "tool": name,
        "status": "error" if is_inner_error else "ok",
        "cached": False,
        "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "result": safe_result,
        "summary": _summarize_result(name, safe_result if isinstance(safe_result, dict) else {}),
        "is_ui_intent": spec.is_ui_intent,
    }


async def execute_tools_parallel(
    calls: List[Tuple[str, Dict[str, Any]]],
    *,
    session_factory: Optional[SessionFactory] = None,
    cache: Optional[AsyncTTLCache] = None,
    default_ttl: float = 45.0,
    timeout_seconds: float = 10.0,
    settings: Optional[CopilotLLMSettings] = None,
) -> List[Dict[str, Any]]:
    tasks: List[Awaitable[Dict[str, Any]]] = [
        execute_tool_call(
            name,
            args,
            session_factory=session_factory,
            cache=cache,
            default_ttl=default_ttl,
            timeout_seconds=timeout_seconds,
            settings=settings,
        )
        for name, args in calls
    ]
    return list(await asyncio.gather(*tasks))
