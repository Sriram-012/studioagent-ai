# Project Status

Last updated: 2026-12-06. Another coding agent can resume from this file.

## Verified working (this machine, Windows, Python 3.14, Node 24)

- Backend automated test suite: 28 passed, 2 skipped (`cd backend; .venv\Scripts\python -m pytest`).
- Cloudflare Workers AI provider adapter implemented (`backend/app/providers/cloudflare.py`) as the default free-tier image provider:
  - `@cf/black-forest-labs/flux-1-schnell` for text-to-image (`cf_flux_schnell`).
  - `@cf/black-forest-labs/flux-2-klein-4b` for reference-image editing and background replacement (`cf_flux_klein`, multipart form with automatic <= 512x512 input resizing).
  - Paid image providers (fal.ai, Gemini image) disabled by default (`ENABLE_PAID_IMAGE_PROVIDERS=false`).
  - Gemini text model (`gemini-3.5-flash-lite`) retained for agent intent understanding and planning (verified live).
  - Conservative free-tier quota limits added: `DAILY_GENERATION_LIMIT=25`, `RATE_LIMIT_PER_MINUTE=4`.
- Real MCP stdio server invoked through the MCP SDK (`inspect_image`, `resize_image`, `convert_image`) and integrated into the LangGraph workflow.
- Agent routing, tool selection, bounded retries (max 2), fallback routing, cost/quota checks, REST API lifecycle, SQLite CRUD/metrics, fakeredis cache/rate limits.
- Frontend TypeScript check (`npm run lint`) and production build pass; live browser UI verified against `http://localhost:3000`.

## Not verified / Remaining blockers

- **Cloudflare live image generation & editing (`tests/test_live.py`)**: `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` were not present in `backend/.env` (placeholders were appended). Once populated, restart the backend and run `cd backend; .venv\Scripts\python -m pytest tests/test_live.py -v` to verify 1 text-to-image and 1 reference-image edit call live.
- **PostgreSQL and real Redis server**: Docker is not installed on this machine; local verification uses SQLite and fakeredis/in-memory fallback. Verify with `docker compose up --build` on a Docker-enabled host.
- **Public deployment**: No GitHub remote is configured yet. Push to GitHub, deploy backend on Render (`render.yaml`) and frontend on Vercel (`frontend/`), and verify public URLs.

## Implemented components

| Area | Location |
| --- | --- |
| Settings | `backend/app/config.py` |
| REST API | `backend/app/main.py`, `backend/app/asgi.py` |
| Agent graph | `backend/app/agent/graph.py`, `state.py`, `tools.py` |
| Providers | `backend/app/providers/` (`cloudflare.py`, `gemini.py`, `fal.py`, `base.py`) |
| MCP server and client | `backend/app/mcp_server/`, `backend/app/mcp_client.py` |
| Database & Cache | `backend/app/db.py`, `backend/app/cache.py`, `backend/app/services.py` |
| Frontend | `frontend/src` |
| Deployment | `Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, `render.yaml`, `frontend/vercel.json` |
