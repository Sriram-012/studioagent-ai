"""MCP client used by the agent to invoke image tools through a real MCP stdio session."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BACKEND_DIR = Path(__file__).resolve().parent.parent


class MCPToolError(RuntimeError):
    pass


class MCPImageClient:
    """Spawns the StudioAgent MCP server over stdio and calls one tool per session."""

    def __init__(self, timeout: float = 30.0):
        self.timeout = timeout

    def _params(self) -> StdioServerParameters:
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "HOME", "USERPROFILE", "TEMP", "TMP")}
        env["PYTHONPATH"] = str(BACKEND_DIR)
        return StdioServerParameters(command=sys.executable, args=["-m", "app.mcp_server.server"],
                                     cwd=str(BACKEND_DIR), env=env)

    async def call(self, tool: str, arguments: dict) -> dict:
        import asyncio

        async def _run() -> dict:
            # Errors are raised after the session closes so they are not wrapped in an ExceptionGroup.
            async with stdio_client(self._params()) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(tool, arguments)
                    text = "".join(getattr(c, "text", "") for c in result.content)
                    is_error = bool(result.isError)
            if is_error:
                raise MCPToolError(text or f"MCP tool {tool} failed")
            try:
                return json.loads(text)
            except ValueError as exc:
                raise MCPToolError(f"MCP tool {tool} returned non-JSON output") from exc

        try:
            return await asyncio.wait_for(_run(), timeout=self.timeout)
        except asyncio.TimeoutError as exc:
            raise MCPToolError(f"MCP tool {tool} timed out") from exc

    async def list_tools(self) -> list[str]:
        async with stdio_client(self._params()) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return [t.name for t in (await session.list_tools()).tools]
