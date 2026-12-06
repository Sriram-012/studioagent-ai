# Project Status

Last updated: 2026-12-06. Another coding agent can resume from this file.

## Verified working (this machine, Windows, Python 3.14, Node 24)

- Backend test suite: 26 passed, 2 skipped (`cd backend; .venv\Scripts\python -m pytest`). The two skipped tests are live provider tests that require `FAL_KEY` or `GEMINI_API_KEY`.
- Real MCP stdio server invoked through the MCP SDK (`inspect_image`, `resize_image`, `convert_image`) and used inside the agent workflow (`tests/test_mcp.py`).
- Agent routing, tool selection, bounded retries (max 2), single fallback, budget checks, failure handling, cost calculation (`tests/test_agent.py`).
- REST API lifecycle with a scripted provider: validation codes, upload limit, token, rate limit, history, feedback, metrics, cache hit, delete (`tests/test_api.py`).
- Database operations on SQLite; Redis store behaviour on fakeredis.
- Frontend production build (`npm run build`) passes with TypeScript checks.
- Live API server starts; `/health` responds; generation without credentials returns 503 `configuration_required`.

## Not verified

- Real image generation: no `FAL_KEY` or `GEMINI_API_KEY` was available. The adapters (`providers/fal.py`, `providers/gemini.py`) are implemented against documented APIs but have never been exercised against the live services. Run `FAL_KEY=... pytest tests/test_live.py` to verify; this incurs small charges.
- PostgreSQL and a real Redis server: Docker is not installed on this machine. Code paths use standard SQLAlchemy and redis-py; verify with `docker compose up --build`.
- Frontend behaviour in a browser against a live backend with real generation.
- Docker images, Render and Vercel deployment. No public URL exists.
- Fal model parameter names (for example Bria `background/replace` input fields) should be confirmed against current fal.ai documentation during the first live run.

## Implemented components

| Area | Location |
| --- | --- |
| Settings | `backend/app/config.py` |
| REST API | `backend/app/main.py`, `backend/app/asgi.py` |
| Agent graph | `backend/app/agent/graph.py`, `state.py`, `tools.py` |
| Providers | `backend/app/providers/` |
| MCP server and client | `backend/app/mcp_server/`, `backend/app/mcp_client.py` |
| Database | `backend/app/db.py` |
| Redis store | `backend/app/cache.py` |
| Services and metrics | `backend/app/services.py` |
| Frontend | `frontend/src` |
| Deployment | `Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `render.yaml`, `frontend/vercel.json` |

## Environment notes

- `mcp` is pinned below 2 because v2 renamed `FastMCP`.
- Tests that create an asyncio event loop need loopback sockets; they hang inside restricted sandboxes on Windows.
- The frontend `output: "standalone"` build can fail with EPERM in restricted sandboxes; rerun outside the sandbox.

## Next steps

1. Add provider keys to `backend/.env` and run live tests.
2. Run `docker compose up --build` and confirm `/health` reports PostgreSQL and Redis.
3. Push to GitHub, deploy to Render and Vercel, record the verified public URLs here.
4. Replace startup table creation with Alembic migrations.
5. Move images to object storage and generation to a worker queue.

## Features not implemented

Video and audio generation, payments, user accounts, batch processing, object storage, migrations.
