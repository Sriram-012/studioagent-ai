"""Typed agent state and request validation."""
from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from ..config import Settings
from ..presets import PRESETS

ALLOWED_MIME = {"image/png", "image/jpeg", "image/webp"}
QUALITY_MODES = ("fast", "balanced", "quality")


class AgentState(TypedDict, total=False):
    # request
    job_id: str
    prompt: str
    preset: str | None
    quality_mode: str
    image: bytes | None
    image_mime: str | None
    # understanding and planning
    input_meta: dict[str, Any]
    intent: dict[str, Any]
    task_type: str
    refined_prompt: str
    plan: dict[str, Any]
    # tool selection and execution
    current_tool: str
    fallback_tool: str | None
    candidates: list[str]
    attempts: int
    retries: int
    fallback_used: bool
    output: bytes | None
    output_mime: str | None
    output_meta: dict[str, Any]
    output_valid: bool
    cost_usd: float
    cost_is_estimated: bool
    provider_used: str | None
    model_used: str | None
    # termination
    status: str  # running | success | failed
    error: str | None
    error_code: str | None
    error_recoverable: bool
    latency_ms: int
    timeline: Annotated[list[dict[str, Any]], operator.add]


class RequestValidationError(ValueError):
    def __init__(self, message: str, code: str = "validation_error"):
        super().__init__(message)
        self.code = code


def sniff_mime(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_request(prompt: str, image: bytes | None, preset: str | None, quality_mode: str,
                     settings: Settings) -> str | None:
    """Validate request inputs. Returns the sniffed image mime type or None. Raises RequestValidationError."""
    prompt = (prompt or "").strip()
    if not prompt and not preset:
        raise RequestValidationError("Provide a prompt or select a preset")
    if len(prompt) > settings.max_prompt_chars:
        raise RequestValidationError(f"Prompt exceeds {settings.max_prompt_chars} characters")
    if preset and preset not in PRESETS:
        raise RequestValidationError(f"Unknown preset: {preset}")
    if quality_mode not in QUALITY_MODES:
        raise RequestValidationError(f"quality_mode must be one of {', '.join(QUALITY_MODES)}")
    if preset and image is None:
        raise RequestValidationError("Presets require an uploaded product image")
    if image is None:
        return None
    if len(image) == 0:
        raise RequestValidationError("Uploaded image is empty")
    if len(image) > settings.max_upload_bytes:
        raise RequestValidationError(f"Image exceeds the {settings.max_upload_mb} MB limit", "payload_too_large")
    mime = sniff_mime(image)
    if mime not in ALLOWED_MIME:
        raise RequestValidationError("Unsupported image type. Use PNG, JPEG or WebP", "unsupported_media_type")
    return mime
