import asyncio
import json
import logging
from typing import Any, AsyncIterator, Callable, Dict, List, Optional, Tuple

from copilot_llm.config import CopilotLLMSettings, is_tavily_configured
from copilot_llm.context_manager import CopilotUIContext, get_session_store
from copilot_llm.prompts import sanitize_evidence_for_llm
from copilot_llm.provider_fallback import (
    _build_openai_client,
    _check_disconnected,
    _classify_openai_error,
    _get_openai_tools,
    _normalize_tool_signature,
    _record_tool_execution_result,
    _should_auto_enable_web_grounding,
)
from copilot_llm.tool_registry import (
    SessionFactory,
    _TOOL_REGISTRY,
    execute_tool_call,
    execute_tools_parallel,
)

logger = logging.getLogger("relief360.copilot_llm")


def build_openai_messages(
    session_id: str,
    user_message: str,
    system_instruction: str,
    *,
    memory_turns: int,
    extra_note: Optional[str] = None,
) -> List[Dict[str, Any]]:
    store = get_session_store()
    rec = store.get_or_create(session_id)
    messages: List[Dict[str, Any]] = [{"role": "system", "content": system_instruction}]
    for turn in list(rec.turns)[-memory_turns:]:
        messages.append(
            {
                "role": "user" if turn.role == "user" else "assistant",
                "content": turn.text,
            }
        )
    final_user_text = f"{user_message}\n\n{extra_note}" if extra_note else user_message
    messages.append({"role": "user", "content": final_user_text})
    return messages


async def stream_tavily_web_search(
    *,
    cfg: CopilotLLMSettings,
    query: str,
    state: Dict[str, Any],
    is_disconnected: Optional[Callable[[], Any]],
) -> AsyncIterator[Dict[str, Any]]:
    """Execute primary live_web_search via Tavily Search API with 120s cache and clean SSE drawer events."""
    if is_disconnected and await _check_disconnected(is_disconnected):
        state["status"] = "cancelled"
        yield {"event": "cancelled", "data": {"reason": "client_disconnected"}}
        return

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


async def stream_openai_flow(
    *,
    cfg: CopilotLLMSettings,
    openai_client_factory: Optional[Callable[[str, str], Any]],
    session_factory: Optional[SessionFactory],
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
    factory = openai_client_factory or (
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
    messages = build_openai_messages(
        session_id,
        effective_message,
        system_instruction,
        memory_turns=cfg.copilot_memory_turns,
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
                session_factory=session_factory,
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
