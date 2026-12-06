"""Provider adapter contracts, tool registry and cost model."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

TEXT_TO_IMAGE = "text_to_image"
IMAGE_EDIT = "image_edit"
BACKGROUND_REPLACE = "background_replace"
TASK_TYPES = (TEXT_TO_IMAGE, IMAGE_EDIT, BACKGROUND_REPLACE)


class ProviderError(Exception):
    """Raised by provider adapters. `recoverable` controls retry eligibility."""

    def __init__(self, message: str, recoverable: bool = False):
        super().__init__(message)
        self.recoverable = recoverable


class ConfigurationRequired(ProviderError):
    def __init__(self, message: str):
        super().__init__(message, recoverable=False)


@dataclass(frozen=True)
class ToolSpec:
    """A selectable tool: one model exposed by one provider."""

    name: str
    provider: str
    model: str
    tasks: tuple[str, ...]
    tier: str  # fast | balanced | quality
    est_cost_usd: float  # estimated cost per output image
    description: str


@dataclass
class ProviderResult:
    image: bytes
    mime: str
    cost_usd: float
    cost_is_estimated: bool
    meta: dict


# Estimated prices per generated image of roughly one megapixel. These are
# estimates based on public provider pricing and are labelled as such in the UI.
TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec("cf_flux_schnell", "cloudflare", "@cf/black-forest-labs/flux-1-schnell", (TEXT_TO_IMAGE,), "fast", 0.0,
             "Cloudflare Workers AI FLUX.1 Schnell: free-tier text-to-image"),
    ToolSpec("cf_flux_klein", "cloudflare", "@cf/black-forest-labs/flux-2-klein-4b",
             (IMAGE_EDIT, BACKGROUND_REPLACE), "balanced", 0.0,
             "Cloudflare Workers AI FLUX.2 Klein 4B: free-tier reference-image editing"),
    ToolSpec("fal_flux_schnell", "fal", "fal-ai/flux/schnell", (TEXT_TO_IMAGE,), "fast", 0.003,
             "FLUX schnell: very fast, low cost text-to-image"),
    ToolSpec("fal_flux_dev", "fal", "fal-ai/flux/dev", (TEXT_TO_IMAGE,), "quality", 0.025,
             "FLUX dev: higher quality text-to-image"),
    ToolSpec("fal_flux_i2i", "fal", "fal-ai/flux/dev/image-to-image", (IMAGE_EDIT,), "balanced", 0.03,
             "FLUX dev image-to-image editing"),
    ToolSpec("fal_bria_bg", "fal", "fal-ai/bria/background/replace", (BACKGROUND_REPLACE,), "balanced", 0.04,
             "Bria background replacement that preserves the product"),
    ToolSpec("gemini_image", "gemini", "gemini-3.1-flash-image",
             (TEXT_TO_IMAGE, IMAGE_EDIT, BACKGROUND_REPLACE), "quality", 0.039,
             "Gemini native image generation and editing"),
)


def get_tool(name: str) -> ToolSpec:
    for tool in TOOLS:
        if tool.name == name:
            return tool
    raise KeyError(name)


class ImageProvider(ABC):
    name: str

    @abstractmethod
    def is_configured(self) -> bool: ...

    def is_image_configured(self) -> bool:
        return self.is_configured()

    @abstractmethod
    async def run(self, tool: ToolSpec, task: str, prompt: str, image: bytes | None, image_mime: str | None,
                  timeout: float) -> ProviderResult: ...


def calculate_cost(tool: ToolSpec, megapixels: float = 1.0) -> float:
    """Estimated cost for one image. fal.ai flux schnell/dev bill per megapixel."""
    if tool.provider == "fal" and tool.model.startswith("fal-ai/flux"):
        return round(tool.est_cost_usd * max(megapixels, 1.0), 6)
    return round(tool.est_cost_usd, 6)
