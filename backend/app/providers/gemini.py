"""Gemini adapter: LLM (intent, planning) and native image generation."""
from __future__ import annotations

import asyncio
import json
import logging

from .base import ConfigurationRequired, ImageProvider, ProviderError, ProviderResult, ToolSpec, calculate_cost

logger = logging.getLogger(__name__)


def _classify(exc: Exception) -> ProviderError:
    text = str(exc)
    code = getattr(exc, "code", None)
    if code in (401, 403) or "API key" in text and "invalid" in text.lower():
        return ConfigurationRequired("Gemini rejected the credentials (check GEMINI_API_KEY)")
    quota_exhausted = "exceeded your current quota" in text.lower() or "RESOURCE_EXHAUSTED" in text and "billing" in text.lower()
    recoverable = (code in (408, 500, 502, 503, 504) or (code == 429 and not quota_exhausted)
                   or isinstance(exc, (asyncio.TimeoutError, TimeoutError)))
    if quota_exhausted:
        return ProviderError('Gemini quota exhausted for this model (enable billing in Google AI Studio)', recoverable=False)
    return ProviderError(f'Gemini error: {text[:200]}', recoverable=recoverable)


class GeminiProvider(ImageProvider):
    name = "gemini"

    def __init__(self, api_key: str, text_model: str, image_model: str, image_enabled: bool = True):
        self._key = api_key
        self.text_model = text_model
        self.image_model = image_model
        self.image_enabled = image_enabled
        self._client = None

    def is_configured(self) -> bool:
        return bool(self._key)

    def is_image_configured(self) -> bool:
        return self.is_configured() and self.image_enabled

    def _get_client(self):
        if not self.is_configured():
            raise ConfigurationRequired("GEMINI_API_KEY is not configured")
        if self._client is None:
            from google import genai

            self._client = genai.Client(api_key=self._key)
        return self._client

    async def complete_json(self, system: str, user: str, timeout: float) -> dict:
        """Ask the text model for a JSON object."""
        from google.genai import types

        client = self._get_client()
        try:
            resp = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=self.text_model,
                    contents=user,
                    config=types.GenerateContentConfig(
                        system_instruction=system, response_mime_type="application/json", temperature=0.2),
                ),
                timeout=timeout,
            )
        except ConfigurationRequired:
            raise
        except Exception as exc:  # noqa: BLE001
            raise _classify(exc) from exc
        try:
            return json.loads(resp.text)
        except (TypeError, ValueError) as exc:
            raise ProviderError("Gemini returned invalid JSON", recoverable=True) from exc

    async def run(self, tool: ToolSpec, task, prompt, image, image_mime, timeout) -> ProviderResult:
        from google.genai import types

        client = self._get_client()
        contents: list = [prompt]
        if image is not None:
            contents.append(types.Part.from_bytes(data=image, mime_type=image_mime or "image/png"))
        try:
            resp = await asyncio.wait_for(
                client.aio.models.generate_content(model=self.image_model, contents=contents), timeout=timeout)
        except ConfigurationRequired:
            raise
        except Exception as exc:  # noqa: BLE001
            raise _classify(exc) from exc
        for cand in resp.candidates or []:
            for part in (cand.content.parts if cand.content else None) or []:
                inline = getattr(part, "inline_data", None)
                if inline and inline.data:
                    return ProviderResult(inline.data, inline.mime_type or "image/png", calculate_cost(tool), True,
                                          {"model": self.image_model})
        raise ProviderError("Gemini returned no image (possibly blocked by safety filters)", recoverable=True)
