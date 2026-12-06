"""StudioAgent MCP server exposing safe image-processing tools over stdio.

Run with: python -m app.mcp_server.server
"""
from mcp.server.fastmcp import FastMCP

from . import image_tools

mcp = FastMCP("studioagent-image-tools")


@mcp.tool()
def inspect_image(image_base64: str) -> dict:
    """Return metadata (format, size, dimensions, luminance statistics) for a base64 encoded image."""
    return image_tools.inspect_image(image_base64)


@mcp.tool()
def resize_image(image_base64: str, width: int, height: int, keep_aspect: bool = True, format: str = "png") -> dict:
    """Resize an image to fit within width x height and return it as base64."""
    return image_tools.resize_image(image_base64, width, height, keep_aspect, format)


@mcp.tool()
def convert_image(image_base64: str, format: str, quality: int = 92) -> dict:
    """Convert an image to png, jpeg or webp and return it as base64."""
    return image_tools.convert_image(image_base64, format, quality)


if __name__ == "__main__":
    mcp.run(transport="stdio")
