"""fal.ai provider adapter using the synchronous fal.run REST endpoint."""
from __future__ import annotations

import base64
import logging

import httpx

from .base import (
    BACKGROUND_REPLACE,
    IMAGE_EDIT,
    TEXT_TO_IMAGE,
    ConfigurationRequired,
    ImageProvider,
    ProviderError,
    ProviderResult,
    ToolSpec,
    calculate_cost,
)

logger = logging.getLogger(__name__)


class FalProvider(ImageProvider):
    name = "fal"

    def __init__(self, api_key: str, base_url: str = "https://fal.run"):
        self._key = api_key
        self._base = base_url

    def is_configured(self) -> bool:
        return bool(self._key)

    def _payload(self, tool: ToolSpec, task: str, prompt: str, image: bytes | None, mime: str | None) -> dict:
        data_uri = None
        if image is not None:
            data_uri = f"data:{mime or 'image/png'};base64,{base64.b64encode(image).decode()}"
        if task == TEXT_TO_IMAGE:
            payload = {"prompt": prompt, "image_size": "square_hd", "num_images": 1, "enable_safety_checker": True}
            if tool.model.endswith("schnell"):
                payload["num_inference_steps"] = 4
            return payload
        if task == IMAGE_EDIT:
            return {"prompt": prompt, "image_url": data_uri, "strength": 0.85, "num_images": 1,
                    "enable_safety_checker": True}
        if task == BACKGROUND_REPLACE:
            return {"prompt": prompt, "image_url": data_uri, "num_images": 1}
        raise ProviderError(f"Unsupported task for fal: {task}")

    async def run(self, tool, task, prompt, image, image_mime, timeout) -> ProviderResult:
        if not self.is_configured():
            raise ConfigurationRequired("FAL_KEY is not configured")
        headers = {"Authorization": f"Key {self._key}", "Content-Type": "application/json"}
        payload = self._payload(tool, task, prompt, image, image_mime)
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(f"{self._base}/{tool.model}", json=payload, headers=headers)
                self._raise_for_status(resp)
                body = resp.json()
                url = self._extract_url(body)
                img_resp = await client.get(url)
                self._raise_for_status(img_resp)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise ProviderError(f"fal.ai network error: {type(exc).__name__}", recoverable=True) from exc
        mime = img_resp.headers.get("content-type", "image/png").split(";")[0]
        width = height = 1024
        first = (body.get("images") or [body.get("image") or {}])[0]
        if isinstance(first, dict):
            width = int(first.get("width") or width)
            height = int(first.get("height") or height)
        cost = calculate_cost(tool, width * height / 1_000_000)
        return ProviderResult(img_resp.content, mime, cost, True, {"model": tool.model, "width": width, "height": height})

    @staticmethod
    def _raise_for_status(resp: httpx.Response) -> None:
        if resp.status_code < 400:
            return
        recoverable = resp.status_code in (408, 429) or resp.status_code >= 500
        if resp.status_code == 401:
            raise ConfigurationRequired("fal.ai rejected the credentials (check FAL_KEY)")
        if resp.status_code == 403:
            # Account-level problem such as exhausted balance: not retryable, but fallback providers may still work.
            try:
                detail = resp.json().get('detail', resp.text)
            except ValueError:
                detail = resp.text
            raise ProviderError(f'fal.ai access denied: {str(detail)[:160]}', recoverable=False)
        raise ProviderError(f"fal.ai HTTP {resp.status_code}: {resp.text[:200]}", recoverable=recoverable)

    @staticmethod
    def _extract_url(body: dict) -> str:
        images = body.get("images")
        if images and isinstance(images, list) and images[0].get("url"):
            return images[0]["url"]
        image = body.get("image")
        if isinstance(image, dict) and image.get("url"):
            return image["url"]
        raise ProviderError("fal.ai response contained no image", recoverable=True)
