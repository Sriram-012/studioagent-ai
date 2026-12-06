"""Real end-to-end generation test. Skipped unless provider credentials are present in the environment."""
import os

import pytest

from app.agent.graph import run_agent
from app.config import Settings
from app.mcp_client import MCPImageClient
from app.providers import build_providers

from .conftest import make_deps, make_image

_cfg = Settings()  # reads backend/.env as well as the process environment
_cf_ready = bool(_cfg.cloudflare_account_id and _cfg.cloudflare_api_token)
_paid_ready = _cfg.enable_paid_image_providers and bool(_cfg.fal_key or _cfg.gemini_api_key)
pytestmark = pytest.mark.skipif(not (_cf_ready or _paid_ready),
                                reason="CLOUDFLARE_ACCOUNT_ID + CLOUDFLARE_API_TOKEN required for live generation")


async def test_live_text_to_image():
    settings = Settings(database_url="sqlite:///:memory:")
    deps = make_deps(settings, build_providers(settings), MCPImageClient(timeout=60))
    final = await run_agent(deps, {"job_id": "live", "prompt": "a ceramic coffee mug on a white studio backdrop",
                                   "preset": None, "quality_mode": "balanced", "image": None, "image_mime": None})
    assert final["status"] == "success", final.get("error")
    assert final["output_meta"]["width"] >= 256


async def test_live_background_replace():
    settings = Settings(database_url="sqlite:///:memory:")
    deps = make_deps(settings, build_providers(settings), MCPImageClient(timeout=60))
    final = await run_agent(deps, {"job_id": "live2", "prompt": "place on a wooden table in a bright room",
                                   "preset": None, "quality_mode": "balanced", "image": make_image((640, 640)),
                                   "image_mime": "image/png"})
    assert final["status"] == "success", final.get("error")
    assert final["output_meta"]["width"] >= 256
