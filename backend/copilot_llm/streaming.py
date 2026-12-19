import asyncio
import json
import logging
import time
from typing import Any, AsyncIterator, Callable, Dict, List, Optional, Tuple
from google.genai import types

from copilot_llm.config import CopilotLLMSettings
from copilot_llm.context_manager import CopilotUIContext, sanitize_untrusted_text
from copilot_llm.prompts import NEWS_UNAVAILABLE_REPLY, sanitize_evidence_for_llm
from copilot_llm.provider_fallback import (
    _append_unique_source,
    _check_disconnected,
    _classify_gemini_error,
    _normalize_tool_signature,
    _record_tool_execution_result,
    _should_auto_enable_web_grounding,
)
from copilot_llm.streaming_openai import (  # noqa: F401 — re-export unified streaming helpers
    build_openai_messages,
    stream_openai_flow,
    stream_tavily_web_search,
)
from copilot_llm.tool_registry import (
    SessionFactory,
    _TOOL_REGISTRY,
    execute_tools_parallel,
    get_gemini_tools,
)

logger = logging.getLogger("relief360.copilot_llm")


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


async def stream_gemini_tools_flow(
    *,
    cfg: CopilotLLMSettings,
    session_factory: Optional[SessionFactory],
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
        last_finish_reason: Optional[str] = None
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
                    for cand in getattr(chunk, "candidates", None) or []:
                        fr = getattr(cand, "finish_reason", None)
                        if fr is not None:
                            last_finish_reason = str(getattr(fr, "value", fr))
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
                logger.error(
                    "Gemini stream failed (model=%s, code=%s, error=%s)",
                    cfg.gemini_model,
                    err_code,
                    repr(exc)[:300],
                )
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
            if not state["accumulated_text"] and not state["stage1_fallback_text"]:
                logger.error(
                    "Gemini returned 0 output tokens (model=%s, finish_reason=%s, round=%s)",
                    cfg.gemini_model,
                    last_finish_reason,
                    round_idx + 1,
                )
                if allow_nvidia_fallback:
                    logger.info("Falling back to NVIDIA Nemotron after 0-token Gemini response.")
                    state["status"] = "fallback_nvidia"
                    return
                if not use_web_grounding:
                    state["status"] = "error"
                    yield {
                        "event": "error",
                        "data": {
                            "code": "empty_response",
                            "message": "Sarthi could not generate a response. Please try again.",
                        },
                    }
                    return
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
                session_factory=session_factory,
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


async def stream_gemini_web_grounding(
    *,
    cfg: CopilotLLMSettings,
    client: Any,
    base_contents: List[types.Content],
    system_instruction: str,
    state: Dict[str, Any],
    is_disconnected: Optional[Callable[[], Any]],
    allow_nvidia_fallback: bool,
) -> AsyncIterator[Dict[str, Any]]:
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
        if not web_turn_chunks and not state["accumulated_text"]:
            logger.error("Gemini web grounding returned 0 output tokens (model=%s)", cfg.gemini_model)
            if allow_nvidia_fallback:
                state["status"] = "fallback_nvidia"
                return
            state["status"] = "error"
            yield {
                "event": "error",
                "data": {
                    "code": "empty_response",
                    "message": "Sarthi could not generate a response. Please try again.",
                },
            }
