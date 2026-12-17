import asyncio
import json
import logging
import time
from typing import Any, AsyncIterator, Callable, Dict, List, Optional, Set, Tuple
from google import genai
from google.genai import errors as genai_errors, types

from copilot_llm.config import CopilotLLMSettings, get_copilot_settings, is_gemini_configured
from copilot_llm.context_manager import (
    CopilotUIContext,
    build_compact_system_prompt,
    get_session_store,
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
        effective_inc = ui_context.selected_incident_id or mem_incident_id
        system_instruction = build_compact_system_prompt(ui_context, memory_incident_id=mem_incident_id)
        tools = get_gemini_tools()

        executed_signatures: Set[str] = set()
        tools_used_names: List[str] = []
        tool_activity_log: List[Dict[str, Any]] = []
        accumulated_text: List[str] = []
        map_actions: List[Dict[str, Any]] = []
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
                payload = res["result"] if isinstance(res["result"], dict) else {"value": res["result"]}
                fn_response_parts.append(types.Part.from_function_response(name=tname, response=payload))

            for d_name, d_payload in duplicate_responses:
                fn_response_parts.append(types.Part.from_function_response(name=d_name, response=d_payload))

            contents.append(types.Content(role="user", parts=fn_response_parts))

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
