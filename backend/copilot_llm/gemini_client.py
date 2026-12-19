import logging
import time
from typing import Any, AsyncIterator, Callable, Dict, List, Optional, Tuple
from google import genai
from google.genai import types
from openai import AsyncOpenAI  # noqa: F401 — re-export for test patching

from copilot_llm.config import (
    CopilotLLMSettings,
    get_copilot_settings,
    is_gemini_configured,
    is_nvidia_configured,
    is_tavily_configured,
    resolve_primary_provider,
)
from copilot_llm.context_manager import CopilotUIContext, build_compact_system_prompt, get_session_store
from copilot_llm.file_handler import AttachmentProcessingError, ValidatedAttachment, build_multimodal_parts
from copilot_llm.orchestrator_branches import run_gemini_branch, run_nvidia_branch
from copilot_llm.prompts import build_tavily_evidence_note
from copilot_llm.provider_fallback import (  # noqa: F401 — backward-compatible barrel exports
    _build_client,
    _build_openai_client,
    _check_disconnected,
    _classify_gemini_error,
    _classify_openai_error,
    _get_openai_tools,
    _get_tavily_openai_tool,
    _normalize_tool_signature,
    _record_tool_execution_result,
    _redact_secret,
    _should_auto_enable_web_grounding,
    classify_hybrid_mode,
)
from copilot_llm.streaming import (  # noqa: F401 — backward-compatible barrel exports
    _append_note_to_contents,
    _extract_chunk_payload,
    _extract_grounding_sources,
    _sanitize_contents_for_web_search,
    stream_gemini_tools_flow,
    stream_gemini_web_grounding,
    stream_openai_flow,
    stream_tavily_web_search,
)
from copilot_llm.tool_registry import SessionFactory

logger = logging.getLogger("relief360.copilot_llm")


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
                "data": {"code": "missing_api_key", "message": "Sarthi is temporarily unavailable. Please try again."},
            }
            return

        effective_message = (message or "").strip()
        if not effective_message and attachments:
            effective_message = "Analyze the attached media in the context of active disaster intelligence."

        gemini_client: Any = None
        media_parts: List[types.Part] = []
        if attachments:
            if not has_gemini:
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
                media_parts = await build_multimodal_parts(gemini_client, attachments, cfg, status_cb=_record_note)
                if status_notes:
                    yield {
                        "event": "status",
                        "data": {"stage": "uploading", "session_id": session_id, "message": status_notes[-1]},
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
            async for ev in stream_tavily_web_search(
                cfg=cfg, query=effective_message, state=state, is_disconnected=is_disconnected
            ):
                yield ev
            if state["status"] in ("cancelled", "error"):
                return
            state["use_web_grounding"] = False
            tavily_note = build_tavily_evidence_note(state.get("tavily_payload"), has_other_tools=use_function_tools)

        if should_try_nvidia_first:
            async for ev in run_nvidia_branch(
                cfg=cfg,
                openai_client_factory=self._openai_client_factory,
                client_factory=self._client_factory,
                session_factory=self._session_factory,
                session_id=session_id,
                effective_message=effective_message,
                system_instruction=system_instruction,
                ui_context=ui_context,
                contents=contents,
                base_contents=base_contents,
                gemini_client=gemini_client,
                state=state,
                is_disconnected=is_disconnected,
                has_gemini=has_gemini,
                has_nvidia=has_nvidia,
                has_tavily=has_tavily,
                use_function_tools=use_function_tools,
                attachments=attachments,
                tavily_note=tavily_note,
            ):
                yield ev
        else:
            if gemini_client is None:
                gemini_client = self._client_factory(cfg.gemini_api_key)
            can_fallback_to_nvidia = has_nvidia and not attachments
            async for ev in run_gemini_branch(
                cfg=cfg,
                openai_client_factory=self._openai_client_factory,
                session_factory=self._session_factory,
                session_id=session_id,
                effective_message=effective_message,
                system_instruction=system_instruction,
                ui_context=ui_context,
                contents=contents,
                base_contents=base_contents,
                gemini_client=gemini_client,
                state=state,
                is_disconnected=is_disconnected,
                can_fallback_to_nvidia=can_fallback_to_nvidia,
                has_tavily=has_tavily,
                use_function_tools=use_function_tools,
                tavily_note=tavily_note,
            ):
                yield ev

        if state["status"] in ("cancelled", "error"):
            return

        final_answer = "".join(state["accumulated_text"]).strip()
        if not final_answer:
            logger.error(
                "Sarthi orchestrator returned 0 output tokens (model=%s, attachments=%s, tools=%s)",
                state.get("active_model"),
                bool(attachments),
                state.get("tools_used_names"),
            )
            yield {
                "event": "error",
                "data": {
                    "code": "empty_response",
                    "message": "Sarthi could not generate a response. Please try again.",
                },
            }
            return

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
