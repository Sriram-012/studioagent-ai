# StudioAgent AI - Multimodal Content Agent

StudioAgent AI turns ordinary product photos into professional marketing imagery through a bounded, state-based AI agent. Sellers upload a product image (or start from text), describe the result they want or pick a photography preset, and the agent plans, selects a tool, generates, validates, retries and records cost and latency.

## Features

- Image upload with type, size and dimension validation.
- Text-to-image generation, image-to-image editing and background replacement.
- Photography presets (white studio, lifestyle, luxury dark, outdoor, flat lay, colour backdrop).
- LangGraph agent: validate, understand intent (Gemini), plan, select tool, execute, validate output, retry (max 2), fallback, finalize.
- MCP server (official Python SDK) with `inspect_image`, `resize_image`, `convert_image`; the agent calls it during validation and downloads use it for format conversion.
- Before-and-after slider, agent timeline, generation history, download (original, PNG, JPEG, WebP).
- Accept or reject feedback; acceptance rate is the primary success metric.
- Measured latency, estimated cost (always labelled as estimated), task success rate.
- PostgreSQL persistence, Redis job state, result cache and rate limiting.
- Spending protection: per-request cost cap, daily budget, per-IP rate limit, optional access token.

## Architecture

```mermaid
flowchart LR
  UI[Next.js frontend] -->|REST| API[FastAPI]
  API --> Agent[LangGraph agent]
  API --> PG[(PostgreSQL)]
  API --> RD[(Redis)]
  Agent -->|stdio| MCP[MCP image tools server]
  Agent --> Gemini[Gemini: intent and image fallback]
  Agent --> Fal[fal.ai: FLUX, Bria]
  Agent --> PG
  Agent --> RD
```

Details are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Repository layout

```
backend/          FastAPI app, LangGraph agent, MCP server, provider adapters, tests
frontend/         Next.js 15, TypeScript, Tailwind CSS, Lucide icons
docs/             Product design, architecture, deployment, interview guide, status
Dockerfile        Backend image
docker-compose.yml  Backend, frontend, PostgreSQL, Redis
render.yaml       Render blueprint for the backend
```

## Local setup

Requirements: Python 3.12 or newer, Node.js 20 or newer, optional Docker.

### Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt -r requirements-dev.txt
copy ..\.env.example .env     # then edit .env
.venv\Scripts\python -m uvicorn app.asgi:app --port 8000
```

On macOS or Linux use `source .venv/bin/activate` and `cp ../.env.example .env`.

With no `DATABASE_URL` change the default is the explicit local fallback `sqlite:///./studioagent.db`. For PostgreSQL set `DATABASE_URL=postgresql://user:pass@host:5432/db`. Tables are created automatically on startup (see Database below).

### Frontend

```powershell
cd frontend
copy .env.example .env.local
npm install
npm run dev
```

Open http://localhost:3000.

### Full stack with Docker

```powershell
copy .env.example .env      # add FAL_KEY and/or GEMINI_API_KEY
docker compose up --build
```

Frontend: http://localhost:3000, API: http://localhost:8000/docs, health: http://localhost:8000/health.

## Environment variables

| Variable | Purpose | Default |
| --- | --- | --- |
| `FAL_KEY` | fal.ai API key (server only) | empty |
| `GEMINI_API_KEY` | Gemini key for intent understanding and image fallback | empty |
| `DATABASE_URL` | PostgreSQL URL, or SQLite fallback | `sqlite:///./studioagent.db` |
| `REDIS_URL` | Redis URL; in-memory fallback if unreachable | `redis://localhost:6379/0` |
| `CORS_ORIGINS` | Comma-separated allowed origins | `http://localhost:3000` |
| `MAX_UPLOAD_MB` | Upload limit | 8 |
| `DAILY_BUDGET_USD` | Daily estimated spend ceiling | 2.00 |
| `MAX_COST_PER_REQUEST_USD` | Per-request estimated cost ceiling | 0.10 |
| `RATE_LIMIT_PER_MINUTE` | Generation requests per IP per minute | 6 |
| `APP_ACCESS_TOKEN` | Required `X-Access-Token` header when set | empty |
| `MAX_RETRIES` | Retries per request (capped at 2) | 2 |
| `PROVIDER_TIMEOUT_SECONDS` | Provider HTTP timeout | 90 |
| `NEXT_PUBLIC_API_URL` | Frontend: backend base URL | `http://localhost:8000` |

Without any provider key the API returns `503 configuration_required` for generation and the UI shows a configuration notice. Nothing is simulated.

## Database

Tables `generations` and `feedback` are created by SQLAlchemy at startup (`Base.metadata.create_all`). To initialise PostgreSQL manually:

```powershell
docker compose up -d postgres
$env:DATABASE_URL="postgresql://studioagent:studioagent@localhost:5432/studioagent"
backend\.venv\Scripts\python -c "from app.db import init_engine; import os; init_engine(os.environ['DATABASE_URL'])"
```

Run this from the `backend` directory. A migration tool such as Alembic is the recommended next step for schema changes (see known limitations).

## Tests

```powershell
cd backend
.venv\Scripts\python -m pytest
```

Covers agent routing, request validation, provider selection, a real MCP stdio server invocation, retry limits, failure handling, cost calculation, database operations, Redis store behaviour and the REST API. `tests/test_live.py` performs real provider calls and runs only when `FAL_KEY` or `GEMINI_API_KEY` is set. Live runs incur provider charges.

## Deployment

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for exact GitHub, Render and Vercel commands.

## Known limitations

- Images are stored in the database (simple, portable); object storage is the production choice.
- Costs are estimates from public pricing; providers do not return billed amounts per request.
- Tables are created at startup; there is no migration history yet.
- Job execution runs inside the API process; a worker queue is needed for horizontal scale.
- Live provider behaviour has been verified only if recorded in [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).
- No user accounts; abuse protection is a shared access token, rate limit and budget cap.
