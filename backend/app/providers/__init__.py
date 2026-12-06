from .base import ImageProvider
from .fal import FalProvider
from .gemini import GeminiProvider


def build_providers(settings) -> dict[str, ImageProvider]:
    return {
        "fal": FalProvider(settings.fal_key),
        "gemini": GeminiProvider(settings.gemini_api_key, settings.gemini_text_model, settings.gemini_image_model),
    }
