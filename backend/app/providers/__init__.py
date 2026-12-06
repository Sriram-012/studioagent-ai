from .base import ImageProvider
from .cloudflare import CloudflareProvider
from .fal import FalProvider
from .gemini import GeminiProvider


def build_providers(settings) -> dict[str, ImageProvider]:
    paid = settings.enable_paid_image_providers
    return {
        "cloudflare": CloudflareProvider(settings.cloudflare_account_id, settings.cloudflare_api_token),
        "fal": FalProvider(settings.fal_key if paid else ""),
        "gemini": GeminiProvider(settings.gemini_api_key, settings.gemini_text_model, settings.gemini_image_model,
                                 image_enabled=paid),
    }
