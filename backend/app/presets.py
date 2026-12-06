"""Professional product photography presets."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Preset:
    id: str
    label: str
    description: str
    task_hint: str  # background_replace | image_edit | text_to_image
    prompt: str


PRESETS: dict[str, Preset] = {
    p.id: p
    for p in [
        Preset(
            "white_studio",
            "White studio",
            "Clean white seamless backdrop with soft shadow, marketplace ready.",
            "background_replace",
            "Product on a pure white seamless studio backdrop, soft diffused lighting, subtle natural contact shadow, sharp focus, e-commerce catalog photography.",
        ),
        Preset(
            "lifestyle_interior",
            "Lifestyle interior",
            "Warm home interior setting with natural window light.",
            "background_replace",
            "Product placed on a wooden table in a bright modern living room, natural window light, shallow depth of field, editorial lifestyle photography.",
        ),
        Preset(
            "luxury_dark",
            "Luxury dark",
            "Dark reflective surface with dramatic rim lighting.",
            "background_replace",
            "Product on a dark polished surface with subtle reflection, dramatic rim lighting, deep charcoal background, premium advertising photography.",
        ),
        Preset(
            "outdoor_natural",
            "Outdoor natural",
            "Soft outdoor scene with natural greenery and daylight.",
            "background_replace",
            "Product outdoors on a stone surface with blurred green foliage, golden hour daylight, natural look, high detail.",
        ),
        Preset(
            "flat_lay",
            "Flat lay",
            "Top-down composition on a neutral textured surface.",
            "background_replace",
            "Top-down flat lay of the product on a neutral linen texture surface, even soft light, minimal composition, space for copy.",
        ),
        Preset(
            "studio_color",
            "Colour backdrop",
            "Solid muted colour backdrop for social media.",
            "background_replace",
            "Product on a solid muted indigo colour backdrop, soft studio lighting, clean modern social media product shot.",
        ),
    ]
}
