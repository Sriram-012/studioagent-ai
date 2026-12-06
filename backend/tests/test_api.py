import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import services
from app.cache import Store
from app.config import Settings
from app.db import Feedback, Generation, init_engine, session_scope
from app.main import create_app
from app.providers.base import ProviderError

from .conftest import InProcessMCP, ScriptedProvider, make_image


@pytest.fixture
def make_client(good_png):
    def _make(providers, **overrides):
        settings = Settings(database_url="sqlite:///:memory:", retry_backoff_seconds=0, fal_key="",
                            gemini_api_key="", **overrides)
        import fakeredis

        store = Store("redis://fake", client=fakeredis.FakeRedis(decode_responses=True))
        app = create_app(settings, store=store, providers=providers, mcp=InProcessMCP())
        return TestClient(app), store

    return _make


def wait_job(client, job_id, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in ("success", "failed"):
            return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")


# ---- request validation and HTTP codes ----
def test_health_and_config_without_credentials(make_client):
    with make_client({"fal": ScriptedProvider("fal", [], configured=False)})[0] as c:
        h = c.get("/health").json()
        assert h["status"] == "ok" and h["redis"]["ok"] is True and h["database"]["dialect"] == "sqlite"
        cfg = c.get("/api/config").json()
        assert cfg["generation_enabled"] is False and len(cfg["presets"]) >= 5
        r = c.post("/api/generations", data={"prompt": "a lamp"})
        assert r.status_code == 503 and r.json()["error"]["code"] == "configuration_required"


def test_request_validation_codes(make_client, good_png):
    with make_client({"fal": ScriptedProvider("fal", [])})[0] as c:
        assert c.post("/api/generations", data={"prompt": ""}).status_code == 400
        assert c.post("/api/generations", data={"prompt": "x" * 2000}).status_code == 400
        assert c.post("/api/generations", data={"prompt": "x", "preset": "nope"}, files={"image": ("a.png", good_png, "image/png")}).status_code == 400
        assert c.post("/api/generations", data={"prompt": "x", "quality_mode": "ultra"}).status_code == 400
        assert c.post("/api/generations", data={"prompt": "x"}, files={"image": ("a.txt", b"hello world", "text/plain")}).status_code == 415
        assert c.post("/api/generations", data={"preset": "white_studio"}).status_code == 400


def test_upload_size_limit(make_client):
    with make_client({"fal": ScriptedProvider("fal", [])}, max_upload_mb=1)[0] as c:
        big = b"\x89PNG\r\n\x1a\n" + b"0" * (1024 * 1024 + 10)
        r = c.post("/api/generations", data={"prompt": "x"}, files={"image": ("a.png", big, "image/png")})
        assert r.status_code == 413


def test_access_token_and_rate_limit(make_client):
    with make_client({"fal": ScriptedProvider("fal", [])}, app_access_token="secret")[0] as c:
        assert c.post("/api/generations", data={"prompt": "x"}).status_code == 401
    with make_client({"fal": ScriptedProvider("fal", [make_image()] * 10)}, rate_limit_per_minute=1)[0] as c:
        assert c.post("/api/generations", data={"prompt": "x"}).status_code == 202
        assert c.post("/api/generations", data={"prompt": "y"}).status_code == 429


# ---- end to end through the API with a scripted provider ----
def test_generation_lifecycle_history_feedback_metrics(make_client, good_png):
    fal = ScriptedProvider("fal", [ProviderError("t", recoverable=True), good_png])
    client, store = make_client({"fal": fal})
    with client as c:
        r = c.post("/api/generations", data={"prompt": "red sneaker on marble", "quality_mode": "fast"},
                   files={"image": ("s.png", good_png, "image/png")})
        assert r.status_code == 202
        job = wait_job(c, r.json()["job_id"])
        assert job["status"] == "success"
        gid = job["generation_id"]
        gen = c.get(f"/api/generations/{gid}").json()
        assert gen["status"] == "success" and gen["retries"] == 1 and gen["cost_usd"] > 0
        assert gen["cost_is_estimated"] is True and gen["latency_ms"] >= 0
        out = c.get(f"/api/generations/{gid}/image?download=true")
        assert out.status_code == 200 and "attachment" in out.headers["content-disposition"]
        assert c.get(f"/api/generations/{gid}/image?kind=input").status_code == 200
        assert c.post(f"/api/generations/{gid}/feedback", json={"accepted": True}).status_code == 201
        hist = c.get("/api/generations").json()["items"]
        assert hist[0]["id"] == gid and hist[0]["accepted"] is True
        m = c.get("/api/metrics").json()
        assert m["total_generations"] == 1 and m["task_success_rate"] == 1.0 and m["acceptance_rate"] == 1.0

        # identical request is served from cache with zero new provider calls
        calls = fal.calls
        r2 = c.post("/api/generations", data={"prompt": "red sneaker on marble", "quality_mode": "fast"},
                    files={"image": ("s.png", good_png, "image/png")})
        job2 = wait_job(c, r2.json()["job_id"])
        assert job2["status"] == "success" and fal.calls == calls
        assert c.get(f"/api/generations/{job2['generation_id']}").json()["cache_hit"] is True

        assert c.delete(f"/api/generations/{gid}").status_code == 204
        assert c.get(f"/api/generations/{gid}").status_code == 404


def test_failed_generation_is_tracked(make_client):
    fal = ScriptedProvider("fal", [ProviderError("bad", recoverable=False)])
    with make_client({"fal": fal})[0] as c:
        job = wait_job(c, c.post("/api/generations", data={"prompt": "a lamp"}).json()["job_id"])
        assert job["status"] == "failed" and job["error_code"] == "generation_failed"
        gen = c.get(f"/api/generations/{job['generation_id']}").json()
        assert gen["status"] == "failed" and gen["has_output"] is False
        assert c.post(f"/api/generations/{gen['id']}/feedback", json={"accepted": True}).status_code == 409
        assert c.get("/api/metrics").json()["task_success_rate"] == 0.0


def test_daily_budget_blocks_requests(make_client):
    with make_client({"fal": ScriptedProvider("fal", [])}, daily_budget_usd=0.0)[0] as c:
        assert c.post("/api/generations", data={"prompt": "x"}).status_code == 402


# ---- database operations ----
def test_database_crud_and_aggregates():
    init_engine("sqlite:///:memory:")
    with session_scope() as db:
        db.add(Generation(id="a", prompt="p", status="success", cost_usd=0.03, latency_ms=1000,
                          output_image=b"x", output_mime="image/png"))
        db.add(Generation(id="b", prompt="p", status="failed", cost_usd=0.0, latency_ms=500))
        db.add(Feedback(generation_id="a", accepted=False))
        db.commit()
    assert services.spent_today() == pytest.approx(0.03)
    m = services.compute_metrics()
    assert m["total_generations"] == 2 and m["task_success_rate"] == 0.5
    assert m["acceptance_rate"] == 0.0 and m["avg_latency_ms"] == 1000
    with session_scope() as db:
        assert db.scalar(select(Generation).where(Generation.id == "b")).status == "failed"


def test_store_memory_fallback_and_redis():
    mem = Store("redis://127.0.0.1:1/0")
    assert mem.backend == "memory" and mem.ping() is False
    mem.set_json("k", {"a": 1}, ttl=5)
    assert mem.get_json("k") == {"a": 1}
    assert mem.incr_with_ttl("c", 60) == 1 and mem.incr_with_ttl("c", 60) == 2
    import fakeredis

    red = Store("redis://fake", client=fakeredis.FakeRedis(decode_responses=True))
    assert red.backend == "redis" and red.ping()
    red.set_json("k", [1, 2], ttl=5)
    assert red.get_json("k") == [1, 2]
    assert red.incr_with_ttl("c", 60) == 1 and red.incr_with_ttl("c", 60) == 2
    red.delete("k")
    assert red.get_json("k") is None


def test_sqlite_directory_creation_and_env_override(tmp_path, monkeypatch):
    from app.db import _prepare_sqlite_url, get_engine

    nested = tmp_path / "nested" / "dir" / "studio.db"
    url = f"sqlite:///{nested.as_posix()}"
    resolved = _prepare_sqlite_url(url)
    assert nested.parent.exists()
    init_engine(resolved)
    assert get_engine().dialect.name == "sqlite"
    assert nested.exists()

    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("DATABASE_URL", "")
    s_render = Settings(_env_file=None)
    assert s_render.database_url == "sqlite:////tmp/studioagent.db"

    monkeypatch.setenv("DATABASE_URL", url)
    s_override = Settings(_env_file=None)
    assert s_override.database_url == url
