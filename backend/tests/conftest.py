import base64
import io

import pytest
from PIL import Image, ImageDraw

from app.agent.graph import AgentDeps
from app.config import Settings
from app.mcp_server import image_tools
from app.providers.base import (
    ConfigurationRequired,
    ImageProvider,
    ProviderError,
    ProviderResult,
)


def make_image(size=(512, 512), fmt="PNG", noisy=True) -> bytes:
    img = Image.new("RGB", size, (200, 40, 40))
    if noisy:
        d = ImageDraw.Draw(img)
        d.ellipse((50, 50, size[0] - 50, size[1] - 50), fill=(20, 120, 220))
        d.rectangle((100, 100, 200, 200), fill=(250, 250, 0))
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


class InProcessMCP:
    """Dispatches to the same pure functions the MCP server wraps; used for fast agent tests."""

    def __init__(self):
        self.calls = []

    async def call(self, tool, arguments):
        self.calls.append(tool)
        return getattr(image_tools, tool)(**arguments)


class ScriptedProvider(ImageProvider):
    """Provider whose behaviour is a script of outcomes: bytes, or an exception to raise."""

    def __init__(self, name, script, configured=True):
        self.name = name
        self.script = list(script)
        self.configured = configured
        self.calls = 0

    def is_configured(self):
        return self.configured

    async def run(self, tool, task, prompt, image, image_mime, timeout):
        self.calls += 1
        outcome = self.script.pop(0) if self.script else self.script_default()
        if isinstance(outcome, Exception):
            raise outcome
        return ProviderResult(outcome, "image/png", 0.03, True, {})

    async def complete_json(self, system, user, timeout):
        raise ProviderError("LLM not scripted", recoverable=False)

    def script_default(self):
        return ProviderError("script exhausted", recoverable=True)


async def _nosleep(_):
    return None


@pytest.fixture
def settings():
    return Settings(database_url="sqlite:///:memory:", gemini_api_key="", fal_key="", retry_backoff_seconds=0)


@pytest.fixture
def mcp():
    return InProcessMCP()


def make_deps(settings, providers, mcp, **kw):
    return AgentDeps(settings=settings, providers=providers, mcp=mcp, sleep=_nosleep, **kw)


@pytest.fixture
def good_png():
    return make_image((512, 512))
