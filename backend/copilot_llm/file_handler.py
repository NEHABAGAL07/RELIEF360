import asyncio
from dataclasses import dataclass
import io
import os
import re
import time
from typing import Any, Awaitable, Callable, Dict, List, Literal, Optional
from fastapi import UploadFile
from google.genai import types

from copilot_llm.config import CopilotLLMSettings

MediaKind = Literal["image", "pdf", "video"]

_EXT_TO_SPEC: Dict[str, tuple[MediaKind, str]] = {
    ".png": ("image", "image/png"),
    ".jpg": ("image", "image/jpeg"),
    ".jpeg": ("image", "image/jpeg"),
    ".webp": ("image", "image/webp"),
    ".pdf": ("pdf", "application/pdf"),
    ".mp4": ("video", "video/mp4"),
    ".mov": ("video", "video/quicktime"),
    ".webm": ("video", "video/webm"),
}

_MIME_TO_SPEC: Dict[str, tuple[MediaKind, str]] = {
    "image/png": ("image", "image/png"),
    "image/jpeg": ("image", "image/jpeg"),
    "image/jpg": ("image", "image/jpeg"),
    "image/webp": ("image", "image/webp"),
    "application/pdf": ("pdf", "application/pdf"),
    "video/mp4": ("video", "video/mp4"),
    "video/quicktime": ("video", "video/quicktime"),
    "video/webm": ("video", "video/webm"),
}


class AttachmentValidationError(ValueError):
    """Raised when an uploaded attachment violates allowed formats or size bounds."""


class AttachmentProcessingError(RuntimeError):
    """Raised when upstream multimodal upload or processing fails or times out."""


@dataclass(frozen=True)
class ValidatedAttachment:
    filename: str
    kind: MediaKind
    mime_type: str
    data: bytes
    size_bytes: int


def sanitize_filename(raw_name: Optional[str], fallback: str = "attachment") -> str:
    base = os.path.basename((raw_name or "").strip())
    clean = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return (clean or fallback)[:120]


def _resolve_media_spec(filename: str, content_type: Optional[str]) -> tuple[MediaKind, str]:
    ext = os.path.splitext(filename.lower())[1]
    mime = (content_type or "").split(";")[0].strip().lower()

    ext_spec = _EXT_TO_SPEC.get(ext)
    mime_spec = _MIME_TO_SPEC.get(mime)

    # Reject explicit mismatched MIME types unless browser gave generic octet-stream/empty
    if ext_spec and mime and mime not in ("application/octet-stream", "binary/octet-stream") and not mime_spec:
        raise AttachmentValidationError(
            f"Unsupported file type for '{filename}'. Allowed formats: PNG, JPEG, WEBP images, PDF (up to 50 MB), and MP4, MOV, WEBM videos."
        )
    if ext_spec and mime_spec and ext_spec[0] != mime_spec[0]:
        raise AttachmentValidationError(
            f"File extension and content type mismatch for '{filename}'."
        )
    spec = ext_spec or mime_spec
    if not spec:
        raise AttachmentValidationError(
            f"Unsupported file '{filename}'. Allowed formats: PNG, JPEG, WEBP images, PDF (up to 50 MB), and MP4, MOV, WEBM videos."
        )
    return spec


def validate_attachment_bytes(
    *,
    filename: Optional[str],
    content_type: Optional[str],
    data: bytes,
    settings: CopilotLLMSettings,
) -> ValidatedAttachment:
    safe_name = sanitize_filename(filename)
    kind, mime_type = _resolve_media_spec(safe_name, content_type)
    size_bytes = len(data)
    if size_bytes == 0:
        raise AttachmentValidationError(f"Uploaded file '{safe_name}' is empty.")

    limit_mb_map = {
        "image": settings.copilot_max_image_mb,
        "pdf": settings.copilot_max_pdf_mb,
        "video": settings.copilot_max_video_mb,
    }
    max_mb = limit_mb_map[kind]
    if size_bytes > max_mb * 1024 * 1024:
        raise AttachmentValidationError(
            f"'{safe_name}' exceeds the {max_mb} MB limit for {kind} files."
        )

    return ValidatedAttachment(
        filename=safe_name,
        kind=kind,
        mime_type=mime_type,
        data=data,
        size_bytes=size_bytes,
    )


async def read_and_validate_uploads(
    uploads: List[UploadFile],
    settings: CopilotLLMSettings,
) -> List[ValidatedAttachment]:
    if len(uploads) > settings.copilot_max_attachments:
        raise AttachmentValidationError(
            f"Too many files attached ({len(uploads)}). Maximum allowed per message is {settings.copilot_max_attachments}."
        )

    validated: List[ValidatedAttachment] = []
    for up in uploads:
        raw = await up.read()
        validated.append(
            validate_attachment_bytes(
                filename=up.filename,
                content_type=up.content_type,
                data=raw,
                settings=settings,
            )
        )
    return validated


def _state_name(file_obj: Any) -> str:
    raw = getattr(file_obj, "state", None)
    val = getattr(raw, "value", raw)
    return str(val or "").upper()


async def _upload_and_wait_active(
    client: Any,
    item: ValidatedAttachment,
    settings: CopilotLLMSettings,
) -> types.Part:
    buf = io.BytesIO(item.data)
    uploaded = await client.aio.files.upload(
        file=buf,
        config=types.UploadFileConfig(mime_type=item.mime_type, display_name=item.filename),
    )

    state = _state_name(uploaded)
    deadline = time.monotonic() + settings.copilot_file_poll_timeout_seconds
    current = uploaded

    while state in ("PROCESSING", "STATE_UNSPECIFIED", ""):
        # If SDK mock/provider returned uri without needing polling, or state already active
        if state == "ACTIVE":
            break
        if time.monotonic() >= deadline:
            raise AttachmentProcessingError(
                f"Processing '{item.filename}' timed out before becoming ready."
            )
        await asyncio.sleep(settings.copilot_file_poll_interval_seconds)
        current = await client.aio.files.get(name=getattr(current, "name", None) or uploaded.name)
        state = _state_name(current)

    if state == "FAILED":
        raise AttachmentProcessingError(f"Sarthi could not process '{item.filename}'.")

    uri = getattr(current, "uri", None)
    if not uri:
        raise AttachmentProcessingError(f"Uploaded media '{item.filename}' did not return a valid file URI.")

    return types.Part.from_uri(file_uri=uri, mime_type=item.mime_type)


async def build_multimodal_parts(
    client: Any,
    attachments: List[ValidatedAttachment],
    settings: CopilotLLMSettings,
    status_cb: Optional[Callable[[str], Awaitable[None]]] = None,
) -> List[types.Part]:
    """
    Convert validated attachments into Gemini Part objects:
    - Images (png/jpeg/webp <= 10 MB): fast low-latency inline bytes
    - Small PDFs (<= inline threshold): fast inline bytes
    - Large PDFs (> inline threshold, up to 50 MB), large images (> 10 MB) & Videos (mp4/mov/webm): Gemini Files API + ACTIVE poll
    """
    inline_image_limit = settings.copilot_inline_image_mb * 1024 * 1024
    inline_pdf_limit = settings.copilot_inline_pdf_mb * 1024 * 1024
    parts: List[types.Part] = []

    for item in attachments:
        use_files_api = (
            item.kind == "video"
            or (item.kind == "image" and item.size_bytes > inline_image_limit)
            or (item.kind == "pdf" and item.size_bytes > inline_pdf_limit)
        )
        if not use_files_api:
            parts.append(types.Part.from_bytes(data=item.data, mime_type=item.mime_type))
        else:
            if status_cb:
                action = (
                    "Uploading & indexing video"
                    if item.kind == "video"
                    else "Uploading PDF document"
                    if item.kind == "pdf"
                    else "Uploading high-resolution image"
                )
                await status_cb(f"{action}: {item.filename}...")
            parts.append(await _upload_and_wait_active(client, item, settings))

    return parts
