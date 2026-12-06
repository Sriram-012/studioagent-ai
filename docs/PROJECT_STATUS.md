# Project Status

Last updated: 2026-12-06. Another coding agent can resume from this file.

## Verified working (this machine, Windows, Python 3.14, Node 24)

- Backend automated test suite (non-live): 27 passed (`cd backend; .venv\Scripts\python -m pytest --ignore=tests/test_live.py`).
- Real MCP stdio server invoked through the MCP SDK (`inspect_image`, `resize_image`, `convert_image`) and used inside the LangGraph agent workflow (`tests/test_mcp.py`, plus live end-to-end run).
- Live Gemini LLM integration (`gemini-3.5-flash-lite`) verified against the live API: intent understanding and prompt refinement ran end to end (`understand_intent: background_replace via gemini`).
- Live LangGraph fallback routing verified end to end: `fal_bria_bg` failed with HTTP 403 (exhausted balance), agent switched cleanly to `gemini_image` fallback, recorded latency (4677 ms), zero cost, failure status and 8-step timeline in SQLite.
- Agent routing, tool selection, bounded retries (max 2), single fallback, provider error classification, budget checks, failure handling, cost calculation (`tests/test_agent.py`).
- REST API lifecycle with a scripted provider: validation codes, upload limit, token, rate limit, history, feedback, metrics, cache hit, delete (`tests/test_api.py`).
- Database operations on SQLite; Redis store behaviour on fakeredis.
- Frontend production build (`npm run build`) passes with TypeScript checks.
- Live browser UI verification against running backend (`http://localhost:8000`) and frontend (`http://localhost:3000`): Workspace status (`Providers ready`), sidebar collapse/expand, History listing and Open restoring the 8-step timeline, Settings service statuses, zero console errors, zero emoji characters.

## Not verified / Blocked by external account billing

- Live image generation (`tests/test_live.py`): both live tests ran against the configured keys in `backend/.env` and failed due to provider account billing/quota limits (not code errors):
  - fal.ai returned HTTP 403: `User is locked. Reason: Exhausted balance. Top up your balance at fal.ai/dashboard/billing.`
  - Gemini image models (`gemini-2.5-flash-image`, `gemini-3.1-flash-lite-image`, `gemini-3.1-flash-image`) returned HTTP 429 `RESOURCE_EXHAUSTED` (quota exhausted / billing not enabled in Google AI Studio).
  - Once either fal.ai balance is topped up or Gemini image billing is enabled, run `cd backend; .venv\Scripts\python -m pytest tests/test_live.py -v` to verify real image output end to end.
- PostgreSQL and a real Redis server: Docker is not installed on this machine. Code paths use standard SQLAlchemy (`psycopg`) and `redis-py`; verify with `docker compose up --build` on a host with Docker.
- Docker images, Render and Vercel deployment. No public URL exists yet.
- fal.ai model parameter names (for example Bria `background/replace` input fields) should be confirmed during the first successful paid live run.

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

- `mcp` is pinned below 2 (`mcp>=1.2,<2`) because v2 renamed `FastMCP`.
- Default Gemini models updated to `gemini-3.5-flash-lite` (text) and `gemini-3.1-flash-image` (image) because `gemini-2.5-flash` is no longer available to new API keys.
- `backend/.env` is excluded by `.gitignore` and never committed.
- Tests that create an asyncio event loop need loopback sockets; they hang inside restricted sandboxes on Windows.

## Next steps

1. Top up fal.ai balance and/or enable billing for Gemini image models in Google AI Studio, then run `tests/test_live.py` and test generation in the UI at `http://localhost:3000`.
2. Run `docker compose up --build` on a Docker-enabled host and confirm `/health` reports PostgreSQL and Redis.
3. Push to GitHub, deploy backend to Render and frontend to Vercel per `docs/DEPLOYMENT.md`, and record verified public URLs here.
4. Replace startup table creation with Alembic migrations.
5. Move images to object storage and generation to a worker queue.

## Features not implemented

Video and audio generation, payments, user accounts, batch processing, object storage, migrations.
