"""Image tool logic shared by the MCP server (pure functions, no I/O side effects)."""
from __future__ import annotations

import base64
import io

from PIL import Image, ImageStat, UnidentifiedImageError

MAX_PIXELS = 40_000_000
FORMATS = {"png": "PNG", "jpeg": "JPEG", "jpg": "JPEG", "webp": "WEBP"}
MIME = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}


class ImageToolError(ValueError):
    pass


def decode(data_b64: str) -> Image.Image:
    try:
        raw = base64.b64decode(data_b64, validate=True)
        img = Image.open(io.BytesIO(raw))
        if img.width * img.height > MAX_PIXELS:
            raise ImageToolError("Image dimensions exceed the safe processing limit")
        img.load()
        return img
    except ImageToolError:
        raise
    except (ValueError, UnidentifiedImageError, OSError) as exc:
        raise ImageToolError(f"Invalid image data: {exc}") from exc


def encode(img: Image.Image, fmt: str, quality: int = 92) -> tuple[str, int]:
    pil_fmt = FORMATS.get(fmt.lower())
    if not pil_fmt:
        raise ImageToolError(f"Unsupported format: {fmt}")
    if pil_fmt == "JPEG" and img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format=pil_fmt, quality=quality)
    data = buf.getvalue()
    return base64.b64encode(data).decode(), len(data)


def inspect_image(image_base64: str) -> dict:
    img = decode(image_base64)
    raw_len = len(base64.b64decode(image_base64))
    gray = img.convert("L")
    stat = ImageStat.Stat(gray)
    return {
        "format": (img.format or "unknown").lower(),
        "width": img.width,
        "height": img.height,
        "mode": img.mode,
        "has_alpha": "A" in img.getbands(),
        "size_bytes": raw_len,
        "mean_luma": round(stat.mean[0], 2),
        "luma_stddev": round(stat.stddev[0], 2),
    }


def resize_image(image_base64: str, width: int, height: int, keep_aspect: bool = True, format: str = "png") -> dict:
    if not (1 <= width <= 4096 and 1 <= height <= 4096):
        raise ImageToolError("Target size must be between 1 and 4096 pixels")
    fmt = format
    img = decode(image_base64)
    if keep_aspect:
        img.thumbnail((width, height), Image.Resampling.LANCZOS)
    else:
        img = img.resize((width, height), Image.Resampling.LANCZOS)
    out, size = encode(img, fmt)
    return {"image_base64": out, "width": img.width, "height": img.height, "format": fmt.lower(),
            "mime": MIME[FORMATS[fmt.lower()]], "size_bytes": size}


def convert_image(image_base64: str, format: str, quality: int = 92) -> dict:
    if not 1 <= quality <= 100:
        raise ImageToolError("Quality must be between 1 and 100")
    fmt = format
    img = decode(image_base64)
    out, size = encode(img, fmt, quality)
    return {"image_base64": out, "width": img.width, "height": img.height, "format": fmt.lower(),
            "mime": MIME[FORMATS[fmt.lower()]], "size_bytes": size}
