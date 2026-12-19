from datetime import datetime, timezone
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
import httpx

from copilot_llm.cache import AsyncTTLCache, get_tool_cache
from copilot_llm.config import CopilotLLMSettings, get_copilot_settings, is_tavily_configured
from copilot_llm.context_manager import sanitize_untrusted_text
from copilot_llm.tool_schemas import LiveWebSearchArgs

logger = logging.getLogger("relief360.copilot_llm")


def _utc_now_iso_safe() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _fetch_tavily_with_cache(
    query: str,
    *,
    max_results: int = 5,
    settings: Optional[CopilotLLMSettings] = None,
    cache: Optional[AsyncTTLCache] = None,
) -> Tuple[Dict[str, Any], bool]:
    """Query Tavily Search API with 120s TTL caching and normalized LIVE WEB SEARCH results."""
    cfg = settings or get_copilot_settings()
    norm_query = re.sub(r"\s+", " ", (query or "").strip())
    p = LiveWebSearchArgs(query=norm_query, max_results=min(max(int(max_results or 5), 1), 5))
    fetched_at = _utc_now_iso_safe()

    if not is_tavily_configured(cfg):
        return (
            {
                "status": "unconfigured",
                "source_label": "LIVE WEB SEARCH",
                "fetched_at": fetched_at,
                "query": p.query,
                "total": 0,
                "results": [],
            },
            False,
        )

    active_cache = cache or get_tool_cache()
    cache_key = active_cache.build_key(
        "live_web_search",
        {
            "query": p.query.lower(),
            "search_depth": "basic",
            "max_results": p.max_results,
        },
    )
    ttl = cfg.tavily_cache_ttl_seconds
    if ttl > 0:
        hit, cached_val = await active_cache.get(cache_key)
        if hit and isinstance(cached_val, dict):
            return cached_val, True

    timeout = httpx.Timeout(cfg.tavily_timeout_seconds)
    headers = {
        "Authorization": f"Bearer {cfg.tavily_api_key.strip()}",
        "Content-Type": "application/json",
    }
    body = {
        "query": p.query,
        "search_depth": "basic",
        "max_results": p.max_results,
        "include_answer": False,
    }

    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            resp = await client.post(cfg.tavily_api_url, headers=headers, json=body)
        if getattr(resp, "status_code", 0) != 200:
            logger.warning("Web search request failed with status=%s", getattr(resp, "status_code", None))
            return (
                {
                    "status": "error",
                    "source_label": "LIVE WEB SEARCH",
                    "fetched_at": fetched_at,
                    "query": p.query,
                    "total": 0,
                    "results": [],
                    "error": "Live news lookup unavailable.",
                },
                False,
            )
        raw_payload = resp.json()
    except httpx.TimeoutException:
        logger.warning("Web search request timed out after %.1fs", cfg.tavily_timeout_seconds)
        return (
            {
                "status": "error",
                "source_label": "LIVE WEB SEARCH",
                "fetched_at": fetched_at,
                "query": p.query,
                "total": 0,
                "results": [],
                "error": "Live news lookup timed out.",
            },
            False,
        )
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        logger.warning("Web search request error: %s", type(exc).__name__)
        return (
            {
                "status": "error",
                "source_label": "LIVE WEB SEARCH",
                "fetched_at": fetched_at,
                "query": p.query,
                "total": 0,
                "results": [],
                "error": "Live news lookup unavailable.",
            },
            False,
        )

    clean_results: List[Dict[str, Any]] = []
    for item in (raw_payload.get("results") or []):
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        if not url.startswith(("https://", "http://")):
            continue
        title = sanitize_untrusted_text(item.get("title") or url, max_len=160) or url
        raw_snippet = item.get("content") or item.get("snippet") or ""
        snippet = sanitize_untrusted_text(raw_snippet, max_len=360) or ""
        entry: Dict[str, Any] = {
            "title": title,
            "url": url,
            "snippet": snippet,
        }
        raw_pub = item.get("published_date")
        if raw_pub:
            pub_clean = sanitize_untrusted_text(str(raw_pub), max_len=48)
            if pub_clean:
                entry["published_date"] = pub_clean
        clean_results.append(entry)
        if len(clean_results) >= p.max_results:
            break

    result_payload: Dict[str, Any] = {
        "status": "ok",
        "source_label": "LIVE WEB SEARCH",
        "fetched_at": fetched_at,
        "query": p.query,
        "total": len(clean_results),
        "results": clean_results,
    }
    if ttl > 0:
        await active_cache.set(cache_key, result_payload, ttl=ttl)
    return result_payload, False


async def search_live_web_tavily(
    query: str,
    *,
    max_results: int = 5,
    settings: Optional[CopilotLLMSettings] = None,
    cache: Optional[AsyncTTLCache] = None,
) -> Dict[str, Any]:
    """Public helper returning structured LIVE WEB SEARCH results with 120s TTL cache."""
    payload, _ = await _fetch_tavily_with_cache(
        query,
        max_results=max_results,
        settings=settings,
        cache=cache,
    )
    return payload
