import base64

import pytest

from app.config import Settings
from app.mcp_client import MCPImageClient

from .conftest import make_image


async def test_real_mcp_server_lists_and_inspects(good_png):
    """Spawns the actual MCP server over stdio and invokes tools through the MCP SDK."""
    client = MCPImageClient(timeout=60)
    tools = await client.list_tools()
    assert {"inspect_image", "resize_image", "convert_image"} <= set(tools)
    b64 = base64.b64encode(good_png).decode()
    meta = await client.call("inspect_image", {"image_base64": b64})
    assert (meta["width"], meta["height"], meta["format"]) == (512, 512, "png")
    resized = await client.call("resize_image", {"image_base64": b64, "width": 128, "height": 128})
    assert resized["width"] == 128
    converted = await client.call("convert_image", {"image_base64": b64, "format": "jpeg"})
    assert converted["mime"] == "image/jpeg"


async def test_real_mcp_rejects_invalid_input():
    client = MCPImageClient(timeout=60)
    from app.mcp_client import MCPToolError

    with pytest.raises(MCPToolError):
        await client.call("inspect_image", {"image_base64": base64.b64encode(b"junk").decode()})


async def test_agent_uses_real_mcp_in_workflow(good_png):
    from app.agent.graph import run_agent

    from .conftest import ScriptedProvider, make_deps

    settings = Settings(database_url="sqlite:///:memory:", retry_backoff_seconds=0)
    deps = make_deps(settings, {"fal": ScriptedProvider("fal", [good_png])}, MCPImageClient(timeout=60))
    final = await run_agent(deps, {"job_id": "m", "prompt": "red sneaker", "preset": None,
                                   "quality_mode": "balanced", "image": good_png, "image_mime": "image/png"})
    assert final["status"] == "success"
    assert final["input_meta"]["width"] == 512 and final["output_meta"]["format"] == "png"
