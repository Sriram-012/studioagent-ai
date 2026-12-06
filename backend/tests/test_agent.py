import pytest

from app.agent.graph import heuristic_intent, run_agent
from app.agent.tools import rank_tools, select_primary_and_fallback
from app.providers.base import (
    BACKGROUND_REPLACE,
    IMAGE_EDIT,
    TEXT_TO_IMAGE,
    ConfigurationRequired,
    ProviderError,
    calculate_cost,
    get_tool,
)

from .conftest import ScriptedProvider, make_deps, make_image


def nodes(final):
    return [t["node"] for t in final["timeline"]]


async def run(deps, **kw):
    initial = {"job_id": "t", "prompt": "studio shot", "preset": None, "quality_mode": "balanced",
               "image": None, "image_mime": None, **kw}
    return await run_agent(deps, initial)


# ---- routing and intent ----
def test_heuristic_routing():
    assert heuristic_intent("a red sneaker", None, False)["task_type"] == TEXT_TO_IMAGE
    assert heuristic_intent("change the background to a beach", None, True)["task_type"] == BACKGROUND_REPLACE
    assert heuristic_intent("make the bag blue", None, True)["task_type"] == IMAGE_EDIT
    assert heuristic_intent("", "white_studio", True)["task_type"] == BACKGROUND_REPLACE


# ---- provider selection ----
def test_provider_selection_by_mode():
    cfg = {"fal", "gemini"}
    fast = rank_tools(TEXT_TO_IMAGE, "fast", cfg, 1.0)
    quality = rank_tools(TEXT_TO_IMAGE, "quality", cfg, 1.0)
    assert fast[0].name == "fal_flux_schnell"
    assert quality[0].tier == "quality"
    primary, fallback = select_primary_and_fallback(fast)
    assert primary.provider == "fal" and fallback.provider == "gemini"


def test_selection_respects_configuration_and_budget():
    assert rank_tools(BACKGROUND_REPLACE, "balanced", set(), 1.0) == []
    only_gemini = rank_tools(BACKGROUND_REPLACE, "balanced", {"gemini"}, 1.0)
    assert [t.name for t in only_gemini] == ["gemini_image"]
    assert select_primary_and_fallback(only_gemini)[1] is None
    assert rank_tools(IMAGE_EDIT, "balanced", {"fal", "gemini"}, 0.001) == []


# ---- cost ----
def test_cost_calculation():
    assert calculate_cost(get_tool("fal_flux_schnell"), 1.0) == 0.003
    assert calculate_cost(get_tool("fal_flux_schnell"), 2.0) == 0.006
    assert calculate_cost(get_tool("fal_flux_schnell"), 0.25) == 0.003  # minimum one megapixel
    assert calculate_cost(get_tool("gemini_image"), 4.0) == 0.039


# ---- successful workflow ----
async def test_success_path_records_mcp_and_timeline(settings, mcp, good_png):
    fal = ScriptedProvider("fal", [good_png])
    deps = make_deps(settings, {"fal": fal, "gemini": ScriptedProvider("gemini", [], configured=False)}, mcp)
    final = await run(deps, prompt="red sneaker on a table", image=good_png, image_mime="image/png")
    assert final["status"] == "success"
    assert nodes(final) == ["validate_request", "understand_intent", "create_plan", "select_tool",
                            "execute_tool", "validate_output", "finalize"]
    assert mcp.calls == ["inspect_image", "inspect_image"]
    assert final["cost_usd"] > 0 and final["latency_ms"] >= 0 and final["retries"] == 0


# ---- retry limits ----
async def test_retries_are_bounded_then_fallback(settings, mcp, good_png):
    err = ProviderError("timeout", recoverable=True)
    fal = ScriptedProvider("fal", [err, err, err, err, err])
    gem = ScriptedProvider("gemini", [good_png])
    gem.is_configured = lambda: True
    final = await run(make_deps(settings, {"fal": fal, "gemini": gem}, mcp), prompt="a lamp", quality_mode="fast")
    assert fal.calls == 3  # initial attempt plus exactly two retries
    assert final["retries"] == 2 and final["fallback_used"] is True
    assert gem.calls == 1 and final["status"] == "success"
    assert nodes(final).count("retry") == 2


async def test_retry_recovers_without_fallback(settings, mcp, good_png):
    fal = ScriptedProvider("fal", [ProviderError("503", recoverable=True), good_png])
    final = await run(make_deps(settings, {"fal": fal}, mcp), prompt="a lamp")
    assert final["status"] == "success" and final["retries"] == 1 and not final["fallback_used"]


# ---- failure handling ----
async def test_non_recoverable_error_skips_retry(settings, mcp):
    fal = ScriptedProvider("fal", [ProviderError("bad request", recoverable=False)])
    final = await run(make_deps(settings, {"fal": fal}, mcp), prompt="a lamp")
    assert final["status"] == "failed" and fal.calls == 1 and final["retries"] == 0
    assert nodes(final)[-1] == "fail"


async def test_total_failure_terminates(settings, mcp):
    err = ProviderError("down", recoverable=True)
    fal = ScriptedProvider("fal", [err] * 10)
    gem = ScriptedProvider("gemini", [err] * 10)
    final = await run(make_deps(settings, {"fal": fal, "gemini": gem}, mcp), prompt="a lamp")
    assert final["status"] == "failed"
    assert fal.calls + gem.calls <= 4  # 1 + 2 retries + 1 fallback
    assert final["cost_usd"] == 0.0


async def test_invalid_output_triggers_retry(settings, mcp, good_png):
    blank = make_image((512, 512), noisy=False)
    fal = ScriptedProvider("fal", [blank, good_png])
    final = await run(make_deps(settings, {"fal": fal}, mcp), prompt="a lamp")
    assert final["status"] == "success" and final["retries"] == 1
    assert fal.calls == 2


async def test_missing_credentials_configuration_required(settings, mcp):
    fal = ScriptedProvider("fal", [], configured=False)
    final = await run(make_deps(settings, {"fal": fal}, mcp), prompt="a lamp")
    assert final["status"] == "failed" and final["error_code"] == "configuration_required"
    assert fal.calls == 0


async def test_provider_credential_error_not_retried(settings, mcp):
    fal = ScriptedProvider("fal", [ConfigurationRequired("bad key")])
    final = await run(make_deps(settings, {"fal": fal}, mcp), prompt="a lamp")
    assert final["error_code"] == "configuration_required" and fal.calls == 1


async def test_budget_limits(settings, mcp):
    fal = ScriptedProvider("fal", [])
    final = await run(make_deps(settings, {"fal": fal}, mcp, spent_today=lambda: 999.0), prompt="a lamp")
    assert final["error_code"] == "budget_exceeded" and fal.calls == 0


async def test_request_validation_in_graph(settings, mcp):
    fal = ScriptedProvider("fal", [])
    final = await run(make_deps(settings, {"fal": fal}, mcp), prompt="", preset=None)
    assert final["status"] == "failed" and final["error_code"] == "validation_error"
    final = await run(make_deps(settings, {"fal": fal}, mcp), prompt="x", image=b"not an image", image_mime=None)
    assert final["status"] == "failed" and fal.calls == 0


def test_provider_error_classification():
    import httpx
    from app.providers.fal import FalProvider
    from app.providers.gemini import _classify

    with pytest.raises(ConfigurationRequired):
        FalProvider._raise_for_status(httpx.Response(401, text="unauthorized"))
    with pytest.raises(ProviderError) as exc_info:
        FalProvider._raise_for_status(httpx.Response(403, json={"detail": "Exhausted balance"}))
    assert exc_info.value.recoverable is False and "Exhausted balance" in str(exc_info.value)

    class _QuotaErr(Exception):
        code = 429

    err = _classify(_QuotaErr("429 RESOURCE_EXHAUSTED: You exceeded your current quota, check billing"))
    assert err.recoverable is False and "quota exhausted" in str(err).lower()


def test_cloudflare_selection_and_adapter_helpers():
    import io
    import httpx
    from PIL import Image
    from app.providers.cloudflare import CloudflareProvider, _fit_reference_image

    t2i = rank_tools(TEXT_TO_IMAGE, "balanced", {"cloudflare"}, 0.10)
    edit = rank_tools(IMAGE_EDIT, "balanced", {"cloudflare"}, 0.10)
    bg = rank_tools(BACKGROUND_REPLACE, "balanced", {"cloudflare"}, 0.10)
    assert [t.name for t in t2i] == ["cf_flux_schnell"]
    assert [t.name for t in edit] == ["cf_flux_klein"]
    assert [t.name for t in bg] == ["cf_flux_klein"]

    big = make_image((800, 600))
    fitted = _fit_reference_image(big)
    im = Image.open(io.BytesIO(fitted))
    assert max(im.width, im.height) <= 512

    with pytest.raises(ConfigurationRequired):
        CloudflareProvider._raise_for_status(httpx.Response(401, json={"errors": [{"message": "Invalid token"}]}))
    with pytest.raises(ProviderError) as exc_info:
        CloudflareProvider._raise_for_status(httpx.Response(429, json={"errors": [{"message": "Rate limit"}]}))
    assert exc_info.value.recoverable is True
