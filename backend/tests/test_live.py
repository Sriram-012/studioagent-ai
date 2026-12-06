"""Real end-to-end generation test. Skipped unless provider credentials are present in the environment."""
import os

import pytest

from app.agent.graph import run_agent
from app.config import Settings
from app.mcp_client import MCPImageClient
from app.providers import build_providers

from .conftest import make_deps, make_image

_cfg = Settings()  # reads backend/.env as well as the process environment
pytestmark = pytest.mark.skipif(not (_cfg.fal_key or _cfg.gemini_api_key),
                                reason="FAL_KEY or GEMINI_API_KEY required for live generation")


async def test_live_text_to_image():
    settings = Settings(database_url="sqlite:///:memory:")
    deps = make_deps(settings, build_providers(settings), MCPImageClient(timeout=60))
    final = await run_agent(deps, {"job_id": "live", "prompt": "a ceramic coffee mug on a white studio backdrop",
                                   "preset": None, "quality_mode": "fast", "image": None, "image_mime": None})
    assert final["status"] == "success", final.get("error")
    assert final["output_meta"]["width"] >= 256 and final["cost_usd"] > 0


async def test_live_background_replace():
    settings = Settings(database_url="sqlite:///:memory:")
    deps = make_deps(settings, build_providers(settings), MCPImageClient(timeout=60))
    final = await run_agent(deps, {"job_id": "live2", "prompt": "place on a wooden table in a bright room",
                                   "preset": None, "quality_mode": "balanced", "image": make_image((768, 768)),
                                   "image_mime": "image/png"})
    assert final["status"] == "success", final.get("error")
