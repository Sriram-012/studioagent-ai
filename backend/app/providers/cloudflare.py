"""Cloudflare Workers AI provider adapter (FLUX.1 Schnell and FLUX.2 Klein 4B)."""
from __future__ import annotations

import base64
import io

import httpx
from PIL import Image

from .base import (
    BACKGROUND_REPLACE,
    IMAGE_EDIT,
    TEXT_TO_IMAGE,
    ConfigurationRequired,
    ImageProvider,
    ProviderError,
    ProviderResult,
    ToolSpec,
)

CF_API_BASE = "https://api.cloudflare.com/client/v4/accounts"
KLEIN_MAX_INPUT_PX = 512


def _sniff_mime(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def _fit_reference_image(data: bytes) -> bytes:
    """Resize reference image to <= 512x512 PNG as required by FLUX.2 Klein 4B."""
    img = Image.open(io.BytesIO(data))
    img.load()
    if img.width > KLEIN_MAX_INPUT_PX or img.height > KLEIN_MAX_INPUT_PX:
        img.thumbnail((KLEIN_MAX_INPUT_PX, KLEIN_MAX_INPUT_PX), Image.Resampling.LANCZOS)
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class CloudflareProvider(ImageProvider):
    name = "cloudflare"

    def __init__(self, account_id: str, api_token: str, base_url: str = CF_API_BASE):
        self._account_id = account_id.strip()
        self._api_token = api_token.strip()
        self._base = base_url.rstrip("/")

    def is_configured(self) -> bool:
        return bool(self._account_id and self._api_token)

    async def run(self, tool: ToolSpec, task: str, prompt: str, image: bytes | None, image_mime: str | None,
                  timeout: float) -> ProviderResult:
        if not self.is_configured():
            raise ConfigurationRequired("CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN are not configured")
        url = f"{self._base}/{self._account_id}/ai/run/{tool.model}"
        headers = {"Authorization": f"Bearer {self._api_token}"}
        trimmed_prompt = prompt.strip()[:2048]
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                if tool.model.endswith("flux-1-schnell") and task == TEXT_TO_IMAGE:
                    resp = await client.post(url, headers=headers, json={"prompt": trimmed_prompt, "steps": 4})
                elif tool.model.endswith("flux-2-klein-4b"):
                    form_data = {"prompt": trimmed_prompt, "width": "1024", "height": "1024"}
                    files = None
                    if image is not None and task in (IMAGE_EDIT, BACKGROUND_REPLACE):
                        ref_bytes = _fit_reference_image(image)
                        files = {"input_image_0": ("input.png", ref_bytes, "image/png")}
                    else:
                        # Force multipart/form-data even without an image file as required by flux-2-klein-4b.
                        files = [(k, (None, v)) for k, v in form_data.items()]
                        form_data = None
                    resp = await client.post(url, headers=headers, data=form_data, files=files)
                else:
                    raise ProviderError(f"Unsupported Cloudflare model/task: {tool.model} / {task}")
                self._raise_for_status(resp)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise ProviderError(f"Cloudflare network error: {type(exc).__name__}", recoverable=True) from exc

        ctype = resp.headers.get("content-type", "").split(";")[0].lower()
        if ctype.startswith("image/"):
            img_bytes = resp.content
            mime = ctype
        else:
            try:
                body = resp.json()
            except ValueError as exc:
                raise ProviderError("Cloudflare returned non-JSON response", recoverable=True) from exc
            if not body.get("success", True):
                errs = body.get("errors") or []
                msg = errs[0].get("message") if errs and isinstance(errs[0], dict) else str(errs)
                raise ProviderError(f"Cloudflare API error: {msg[:180]}", recoverable=False)
            b64 = (body.get("result") or {}).get("image")
            if not b64:
                raise ProviderError("Cloudflare response contained no image", recoverable=True)
            img_bytes = base64.b64decode(b64)
            mime = _sniff_mime(img_bytes)
        return ProviderResult(img_bytes, mime, 0.0, True, {"model": tool.model, "tier": "free"})

    @staticmethod
    def _raise_for_status(resp: httpx.Response) -> None:
        if resp.status_code < 400:
            return
        if resp.status_code in (401, 403):
            raise ConfigurationRequired("Cloudflare rejected the credentials (check CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN)")
        recoverable = resp.status_code in (408, 429) or resp.status_code >= 500
        try:
            body = resp.json()
            errs = body.get("errors") or []
            detail = errs[0].get("message") if errs and isinstance(errs[0], dict) else resp.text
        except ValueError:
            detail = resp.text
        raise ProviderError(f"Cloudflare HTTP {resp.status_code}: {str(detail)[:180]}", recoverable=recoverable)
