from typing import Any, AsyncIterator, Callable, Dict, List, Optional
from google.genai import types

from copilot_llm.config import CopilotLLMSettings
from copilot_llm.context_manager import CopilotUIContext
from copilot_llm.file_handler import ValidatedAttachment
from copilot_llm.prompts import build_tavily_evidence_note
from copilot_llm.streaming import (
    _append_note_to_contents,
    stream_gemini_tools_flow,
    stream_gemini_web_grounding,
    stream_openai_flow,
    stream_tavily_web_search,
)
from copilot_llm.tool_registry import SessionFactory


async def run_nvidia_branch(
    *,
    cfg: CopilotLLMSettings,
    openai_client_factory: Optional[Callable[[str, str], Any]],
    client_factory: Callable[[str], Any],
    session_factory: Optional[SessionFactory],
    session_id: str,
    effective_message: str,
    system_instruction: str,
    ui_context: CopilotUIContext,
    contents: List[types.Content],
    base_contents: List[types.Content],
    gemini_client: Any,
    state: Dict[str, Any],
    is_disconnected: Optional[Callable[[], Any]],
    has_gemini: bool,
    has_nvidia: bool,
    has_tavily: bool,
    use_function_tools: bool,
    attachments: Optional[List[ValidatedAttachment]],
    tavily_note: Optional[str],
) -> AsyncIterator[Dict[str, Any]]:
    async for ev in stream_openai_flow(
        cfg=cfg,
        openai_client_factory=openai_client_factory,
        session_factory=session_factory,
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
            async for ev in stream_tavily_web_search(
                cfg=cfg, query=effective_message, state=state, is_disconnected=is_disconnected
            ):
                yield ev
            if state["status"] in ("cancelled", "error"):
                return
            handoff_note = build_tavily_evidence_note(
                state.get("tavily_payload"), has_other_tools=bool(state["gathered_tool_evidence"])
            )
            async for ev in stream_openai_flow(
                cfg=cfg,
                openai_client_factory=openai_client_factory,
                session_factory=session_factory,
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
            if state["status"] == "fallback_gemini":
                state["status"] = "ok"
                g_client = gemini_client or client_factory(cfg.gemini_api_key)
                async for ev in stream_gemini_tools_flow(
                    cfg=cfg,
                    session_factory=session_factory,
                    client=g_client,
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
        else:
            g_client = gemini_client or client_factory(cfg.gemini_api_key)
            async for ev in stream_gemini_web_grounding(
                cfg=cfg,
                client=g_client,
                base_contents=base_contents,
                system_instruction=system_instruction,
                state=state,
                is_disconnected=is_disconnected,
                allow_nvidia_fallback=has_nvidia and not attachments,
            ):
                yield ev
            if state["status"] == "fallback_nvidia":
                state["status"] = "ok"
                fallback_note = build_tavily_evidence_note(
                    {"status": "error", "results": []}, has_other_tools=bool(state["gathered_tool_evidence"])
                )
                async for ev in stream_openai_flow(
                    cfg=cfg,
                    openai_client_factory=openai_client_factory,
                    session_factory=session_factory,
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

    elif state["status"] == "fallback_gemini":
        state["status"] = "ok"
        if not state["tavily_executed"]:
            state["executed_signatures"].clear()
        g_client = gemini_client or client_factory(cfg.gemini_api_key)
        if use_function_tools or state["tavily_executed"]:
            async for ev in stream_gemini_tools_flow(
                cfg=cfg,
                session_factory=session_factory,
                client=g_client,
                contents=_append_note_to_contents(contents, tavily_note),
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
            async for ev in stream_gemini_web_grounding(
                cfg=cfg,
                client=g_client,
                base_contents=base_contents,
                system_instruction=system_instruction,
                state=state,
                is_disconnected=is_disconnected,
                allow_nvidia_fallback=False,
            ):
                yield ev


async def run_gemini_branch(
    *,
    cfg: CopilotLLMSettings,
    openai_client_factory: Optional[Callable[[str, str], Any]],
    session_factory: Optional[SessionFactory],
    session_id: str,
    effective_message: str,
    system_instruction: str,
    ui_context: CopilotUIContext,
    contents: List[types.Content],
    base_contents: List[types.Content],
    gemini_client: Any,
    state: Dict[str, Any],
    is_disconnected: Optional[Callable[[], Any]],
    can_fallback_to_nvidia: bool,
    has_tavily: bool,
    use_function_tools: bool,
    tavily_note: Optional[str],
) -> AsyncIterator[Dict[str, Any]]:
    if use_function_tools or (has_tavily and state["tavily_executed"]) or not state["use_web_grounding"]:
        async for ev in stream_gemini_tools_flow(
            cfg=cfg,
            session_factory=session_factory,
            client=gemini_client,
            contents=_append_note_to_contents(contents, tavily_note),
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
            {"status": "error", "results": []}, has_other_tools=bool(state["gathered_tool_evidence"])
        )
        async for ev in stream_openai_flow(
            cfg=cfg,
            openai_client_factory=openai_client_factory,
            session_factory=session_factory,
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
    elif has_tavily and state["use_web_grounding"] and not state["tavily_executed"]:
        async for ev in stream_tavily_web_search(
            cfg=cfg, query=effective_message, state=state, is_disconnected=is_disconnected
        ):
            yield ev
        if state["status"] in ("cancelled", "error"):
            return
        handoff_note = build_tavily_evidence_note(
            state.get("tavily_payload"), has_other_tools=bool(state["gathered_tool_evidence"])
        )
        async for ev in stream_gemini_tools_flow(
            cfg=cfg,
            session_factory=session_factory,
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
        if state["status"] == "fallback_nvidia":
            state["status"] = "ok"
            async for ev in stream_openai_flow(
                cfg=cfg,
                openai_client_factory=openai_client_factory,
                session_factory=session_factory,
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
    elif not has_tavily and state["use_web_grounding"]:
        async for ev in stream_gemini_web_grounding(
            cfg=cfg,
            client=gemini_client,
            base_contents=base_contents,
            system_instruction=system_instruction,
            state=state,
            is_disconnected=is_disconnected,
            allow_nvidia_fallback=can_fallback_to_nvidia,
        ):
            yield ev
        if state["status"] == "fallback_nvidia":
            state["status"] = "ok"
            fb_note = build_tavily_evidence_note(
                {"status": "error", "results": []}, has_other_tools=bool(state["gathered_tool_evidence"])
            )
            async for ev in stream_openai_flow(
                cfg=cfg,
                openai_client_factory=openai_client_factory,
                session_factory=session_factory,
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
