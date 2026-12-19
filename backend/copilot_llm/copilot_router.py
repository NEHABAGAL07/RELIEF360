import json
from typing import Any, AsyncIterator, Dict, List, Optional
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ValidationError

from copilot_llm.cache import get_tool_cache
from copilot_llm.config import (
    get_copilot_settings,
    is_gemini_configured,
    is_nvidia_configured,
    resolve_primary_provider,
)
from copilot_llm.context_manager import CopilotUIContext, get_session_store
from copilot_llm.file_handler import AttachmentValidationError, read_and_validate_uploads
from copilot_llm.gemini_client import GeminiCopilotOrchestrator
from copilot_llm.tool_registry import list_registered_tools

router = APIRouter(prefix="/api/copilot/v2", tags=["copilot-llm"])


class CopilotStreamRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2500)
    session_id: str = Field(default="default", min_length=1, max_length=100)
    context: CopilotUIContext = Field(default_factory=CopilotUIContext)


class ClearSessionRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=100)
    clear_cache: bool = False


def _format_sse(event: str, data: Dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@router.get("/status")
def copilot_v2_status() -> Dict[str, Any]:
    cfg = get_copilot_settings()
    primary = resolve_primary_provider(cfg)
    gemini_ready = is_gemini_configured(cfg)
    nvidia_ready = is_nvidia_configured(cfg)
    configured = gemini_ready or nvidia_ready

    if primary == "nvidia":
        provider_name = "nvidia"
        sdk_name = "openai"
        model_name = cfg.nvidia_model
        fallback_provider = "google_gemini" if gemini_ready else None
        fallback_model = cfg.gemini_model if gemini_ready else None
    else:
        provider_name = "google_gemini"
        sdk_name = "google-genai"
        model_name = cfg.gemini_model
        fallback_provider = "nvidia" if nvidia_ready else None
        fallback_model = cfg.nvidia_model if nvidia_ready else None

    tools = list_registered_tools()
    return {
        "provider": provider_name,
        "sdk": sdk_name,
        "model": model_name,
        "fallback_provider": fallback_provider,
        "fallback_model": fallback_model,
        "configured": configured,
        "read_only": True,
        "tool_count": len(tools),
        "tools": tools,
        "cache": get_tool_cache().stats(),
    }


@router.post("/stream")
async def stream_copilot_v2(
    payload: CopilotStreamRequest,
    request: Request,
):
    """Stream Gemini responses, tool execution telemetry, and map actions over SSE."""
    orchestrator = GeminiCopilotOrchestrator()

    async def event_generator() -> AsyncIterator[str]:
        async for evt in orchestrator.stream_chat(
            session_id=payload.session_id,
            message=payload.message.strip(),
            ui_context=payload.context,
            is_disconnected=request.is_disconnected,
        ):
            yield _format_sse(evt["event"], evt["data"])

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/chat-with-files")
async def stream_copilot_v2_with_files(
    request: Request,
    message: str = Form(default=""),
    session_id: str = Form(default="default"),
    context_json: str = Form(default="{}"),
    files: List[UploadFile] = File(default=[]),
):
    """Stream Sarthi multimodal responses with images, PDFs, and videos over SSE."""
    clean_msg = (message or "").strip()
    if not clean_msg and not files:
        raise HTTPException(
            status_code=422,
            detail="Please enter a message or attach a supported image, PDF, or video.",
        )

    try:
        raw_ctx = json.loads(context_json or "{}")
        ui_context = CopilotUIContext(**raw_ctx) if isinstance(raw_ctx, dict) else CopilotUIContext()
    except (json.JSONDecodeError, ValidationError) as exc:
        raise HTTPException(status_code=422, detail="Invalid workspace context payload.") from exc

    settings = get_copilot_settings()
    try:
        validated_files = await read_and_validate_uploads(files, settings)
    except AttachmentValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    orchestrator = GeminiCopilotOrchestrator(settings=settings)

    async def event_generator() -> AsyncIterator[str]:
        async for evt in orchestrator.stream_chat(
            session_id=session_id.strip() or "default",
            message=clean_msg,
            ui_context=ui_context,
            attachments=validated_files,
            is_disconnected=request.is_disconnected,
        ):
            yield _format_sse(evt["event"], evt["data"])

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/session/clear")
async def clear_copilot_v2_session(payload: ClearSessionRequest) -> Dict[str, Any]:
    cleared = get_session_store().clear_session(payload.session_id)
    if payload.clear_cache:
        await get_tool_cache().clear()
    return {
        "session_id": payload.session_id,
        "cleared": cleared,
        "cache_cleared": payload.clear_cache,
    }


@router.get("/history/{session_id}")
def read_copilot_v2_history(session_id: str) -> Dict[str, Any]:
    turns = get_session_store().get_history(session_id)
    return {
        "session_id": session_id,
        "turns": turns,
        "count": len(turns),
    }
