# StudioAgent AI - Multimodal Content Agent

StudioAgent AI is a full-stack multimodal AI agent application that helps e-commerce sellers and content creators turn ordinary product photos into studio-grade marketing assets. Users upload a product photo (or start from text), describe the desired scene or choose a photography preset, and a bounded LangGraph agent plans the workflow, selects the appropriate model, executes generation or editing, validates the output through a Model Context Protocol (MCP) server, and tracks latency, estimated cost, and user acceptance.

## Live Demo and Repository

- **GitHub Repository**: https://github.com/Sriram-012/studioagent-ai
- **Live Frontend (Permanent Vercel Domain)**: https://studioagent-ai.vercel.app
- **Live Backend API (Render)**: https://studioagent-ai-backend.onrender.com
- **Backend Health Endpoint**: https://studioagent-ai-backend.onrender.com/health
- **Interactive API Docs**: https://studioagent-ai-backend.onrender.com/docs

### Recruiter Demo Access

To prevent unrestricted public API usage on free-tier infrastructure, generation endpoints (`POST /api/generations` and `DELETE /api/generations/{id}`) are protected by a server-side `APP_ACCESS_TOKEN` sent via the `X-Access-Token` header.

- **Public read-only inspection**: Recruiters can open the live frontend, inspect the Workspace, History, Settings, `/health`, and `/docs` endpoints without a token.
- **Interactive generation demo**: Request a temporary demo access token directly from the repository owner, open **Settings** in the web app, paste the token into the **Access token** field, and save (stored in browser `localStorage` only; provider API keys never leave the backend).
- **Local evaluation**: Clone the repository and run with your own free-tier Cloudflare Workers AI and Gemini API keys using the local setup instructions below.

## Real-World Problem Statement

Small e-commerce sellers and independent creators frequently shoot product photos on smartphones in cluttered environments. Producing consistent catalog photography, lifestyle scenes, and marketplace-ready backgrounds traditionally requires studio shoots or manual retouching. Generic image generators require prompt engineering skill, lack automated output quality checks, and offer no visibility into latency, failure rates, or API spend. StudioAgent AI solves this with a structured, auditable agent pipeline that validates inputs, refines prompts, routes to purpose-built image models, checks output integrity, and measures user acceptance.

## Application Screenshots

Real captures from the running StudioAgent AI application (no fabricated images or mock outputs):

### Creative Workspace and Generated Asset

![StudioAgent AI Workspace](docs/screenshots/workspace.png)

### Agent Execution Timeline and MCP Validation

![StudioAgent AI Agent Execution Timeline](docs/screenshots/agent-timeline.png)

## Key Features

- **Multimodal Workflows**: Text-to-image generation, reference-image editing, and background replacement.
- **Product Photography Presets**: Six structured presets (`white_studio`, `lifestyle_interior`, `luxury_dark`, `outdoor_natural`, `flat_lay`, `studio_color`).
- **Bounded LangGraph Agent**: Typed state machine with explicit nodes, conditional routing, bounded retries (maximum 2), single fallback routing, and deterministic termination.
- **Real MCP Tool Integration**: Official Python MCP SDK server over stdio exposing `inspect_image`, `resize_image`, and `convert_image`.
- **Before-and-After Comparison**: Interactive slider and side-by-side viewer with PNG, JPEG, and WebP download conversion through MCP.
- **Observability and Feedback**: Step-by-step agent activity timeline, generation history, actual latency measurement, clearly labelled estimated API cost, task success rate, and user accept/reject feedback (primary product metric: acceptance rate).
- **Quota and Abuse Protection**: Upload size/type/dimension validation, per-IP rate limiting, daily free-tier generation cap, per-request and daily cost ceilings, and optional `X-Access-Token` authentication.

## Technology Stack

| Layer | Technologies |
| --- | --- |
| Backend | Python 3.12+ (tested on 3.14 locally, 3.12 in Docker), FastAPI, Uvicorn, Pydantic v2, httpx |
| Agent Orchestration | LangGraph (typed `StateGraph`), Google GenAI SDK (`google-genai`) |
| Image Generation & Editing | Cloudflare Workers AI (`@cf/black-forest-labs/flux-1-schnell`, `@cf/black-forest-labs/flux-2-klein-4b`); optional modular adapters for fal.ai and Gemini image models |
| Tool Protocol | Model Context Protocol (MCP) official Python SDK (`mcp>=1.2,<2`), Pillow |
| Data & Caching | SQLAlchemy 2.0 (PostgreSQL via `psycopg` supported; SQLite active in current free-tier deployment), Redis (`redis-py` supported; in-memory store fallback active in current deployment) |
| Frontend | Next.js 15, React 19, TypeScript, Tailwind CSS, Geist typography, Lucide icons |
| Testing & Deployment | pytest, pytest-asyncio, fakeredis, Docker, Docker Compose, Render, Vercel, GitHub |

## System Architecture

```mermaid
flowchart TB
  subgraph Client["Frontend (Vercel / Next.js)"]
    UI["Workspace, History, Settings, Before/After Viewer"]
  end

  subgraph Backend["Backend API (Render / FastAPI + Docker)"]
    REST["REST Layer: validation, X-Access-Token, rate limit, daily cap"]
    SVC["Job Service: async execution, caching, metrics"]
    subgraph Agent["LangGraph State Machine"]
      V["validate_request"] --> U["understand_intent"]
      U --> P["create_plan"] --> S["select_tool"] --> E["execute_tool"]
      E --> VO["validate_output"]
      E -. "recoverable error (max 2)" .-> R["retry"] --> E
      VO -. "invalid output (max 2)" .-> R
      E -. "exhausted + fallback available" .-> FB["fallback"] --> E
      VO --> F["finalize"]
      V --> X["fail"]
      S --> X
      E --> X
    end
    MCPC["MCP Stdio Client"]
  end

  MCPS["MCP Server: inspect_image, resize_image, convert_image"]
  CF["Cloudflare Workers AI (FLUX.1 Schnell / FLUX.2 Klein 4B)"]
  GEM["Gemini LLM (Intent & Prompt Refinement)"]
  DB[("SQLite (current prod) / PostgreSQL (supported)")]
  CACHE[("In-memory fallback (current prod) / Redis (supported)")]

  UI -->|HTTPS REST| REST --> SVC --> Agent
  Agent --> MCPC -->|stdio| MCPS
  Agent --> CF
  Agent --> GEM
  SVC --> DB
  SVC --> CACHE
```

Detailed design notes are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/PRODUCT_DESIGN.md](docs/PRODUCT_DESIGN.md).

## LangGraph Agent Workflow

Implemented in [backend/app/agent/graph.py](backend/app/agent/graph.py) using a typed `AgentState` and explicit conditional edges:

1. `validate_request`: Checks prompt/preset/upload limits, sniffs magic bytes, and invokes MCP `inspect_image` to verify dimensions (64-4096 px).
2. `understand_intent`: Calls Gemini (`gemini-3.5-flash-lite`) for structured JSON task classification (`text_to_image`, `image_edit`, `background_replace`) and prompt refinement. Falls back to a labelled deterministic heuristic if the LLM is unavailable or geo-restricted.
3. `create_plan`: Builds a structured execution plan with step list and retry policy.
4. `select_tool`: Ranks eligible tools by task type, configured provider, quality mode, and budget ceiling, selecting primary and optional cross-provider fallback tools.
5. `execute_tool`: Invokes the selected provider adapter with timeouts and structured error classification.
6. `validate_output`: Calls MCP `inspect_image` on the generated asset to reject corrupted, undersized (< 256 px), or blank (`luma_stddev < 2.0`) outputs.
7. `retry` / `fallback`: Bounded retry loop (maximum 2 retries) and at most one fallback switch.
8. `finalize` / `fail`: Records final status, cost, latency, and timeline, then terminates at `END` (with LangGraph `recursion_limit=25` as a secondary guard).

## MCP Tool Integration

`backend/app/mcp_server/server.py` runs an official Python MCP SDK server (`FastMCP`) over stdio exposing three safe image-processing tools backed by Pillow with pixel-count caps:

- `inspect_image`: Returns format, dimensions, color mode, alpha presence, byte size, and luminance statistics.
- `resize_image`: Aspect-preserving or exact resizing up to 4096 px.
- `convert_image`: Converts images between PNG, JPEG, and WebP with configurable quality.

`backend/app/mcp_client.py` opens real MCP stdio sessions during agent input/output validation (`inspect_image`) and on-demand format conversion during asset download (`convert_image`).

## Gemini and Cloudflare Workers AI Integration

- **Cloudflare Workers AI (default free-tier image provider)**: Implemented in [backend/app/providers/cloudflare.py](backend/app/providers/cloudflare.py).
  - Text-to-image uses `@cf/black-forest-labs/flux-1-schnell` (`steps: 4`, JSON API).
  - Reference-image editing and background replacement use `@cf/black-forest-labs/flux-2-klein-4b` (`multipart/form-data` with `input_image_0`, automatically resized to <= 512x512 px as required by the model).
- **Gemini LLM**: Implemented in [backend/app/providers/gemini.py](backend/app/providers/gemini.py) using `google-genai` (`gemini-3.5-flash-lite`) for structured JSON intent classification and prompt refinement. Paid image generation adapters (`fal.ai` and Gemini image models) remain modularly implemented and disabled by default (`ENABLE_PAID_IMAGE_PROVIDERS=false`).

## Retry and Fallback Mechanisms

- **Recoverable errors** (HTTP 408, 429 rate limits, 5xx, network timeouts, or MCP-rejected blank/undersized outputs) retry with linear backoff up to `MAX_RETRIES` (hard-capped at 2).
- **Non-recoverable errors** (invalid credentials, quota exhaustion, invalid requests) fail fast without wasting retries.
- **Cross-provider fallback**: When a second image provider is configured and enabled, the agent switches once after retries are exhausted (never after credential errors).
- **Intent fallback**: If Gemini text planning is unreachable or region-restricted (e.g., `FAILED_PRECONDITION` from a cloud region), the workflow logs a warning in the timeline and continues cleanly using a rule-based heuristic.

## Performance, Cost Tracking, and Verified Production Run

Every run persists actual end-to-end latency (`latency_ms`), estimated cost (`cost_usd`, always labelled as estimated), retry count, fallback flag, cache-hit flag, and user feedback (`accepted`). Identical requests are served from cache at `$0.0000`.

### Verified Production Observation (Single Run)

One end-to-end production image-editing run was verified on the deployed Render + Cloudflare Workers AI stack (`task_type: background_replace`, model `@cf/black-forest-labs/flux-2-klein-4b`):

- **Observed latency**: 26.1 seconds (26,100 ms, including MCP input/output inspection and Cloudflare inference)
- **Estimated cost**: `$0.0000` (Cloudflare Workers AI free tier)
- **Outcome**: 1 successful production run (1024x1024 JPEG output validated via MCP `inspect_image`)

Note: This reflects a single observed production execution, not a statistically validated latency or reliability benchmark.

## Verified Testing Results

- **Backend automated suite (`pytest --ignore=tests/test_live.py`)**: 29 passed (agent routing, request validation, tool selection, bounded retry cap, fallback routing, provider error classification, cost calculation, SQLite directory creation and env overrides, Redis/fakeredis caching and rate limits, REST API lifecycle, and real MCP stdio server tool invocation).
- **Live Cloudflare Workers AI tests (`pytest tests/test_live.py -v`)**: 2 passed (`test_live_text_to_image` on `flux-1-schnell` and `test_live_background_replace` on `flux-2-klein-4b`).
- **Frontend verification**: `npm run lint` (`tsc --noEmit`) and `npm run build` passed; live browser E2E verification confirmed image rendering, timeline inspection, accept feedback, history persistence, and zero console errors.

## Installation and Local Execution

Prerequisites: Python 3.12+ and Node.js 20+.

### 1. Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt -r requirements-dev.txt
copy ..\.env.example .env
# Edit backend/.env with your CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN, and GEMINI_API_KEY
.venv\Scripts\python -m uvicorn app.asgi:app --port 8000
```

On macOS/Linux, use `source .venv/bin/activate` and `cp ../.env.example .env`.

### 2. Frontend

```powershell
cd frontend
copy .env.example .env.local
npm install
npm run dev
```

Open `http://localhost:3000`.

### 3. Running Tests

```powershell
cd backend
.venv\Scripts\python -m pytest --ignore=tests/test_live.py
# Optional live Cloudflare test (uses free-tier neuron quota):
.venv\Scripts\python -m pytest tests/test_live.py -v
```

### 4. Docker Compose (Optional Local Full Stack with PostgreSQL and Redis)

```powershell
copy .env.example .env
docker compose up --build
```

## Environment Variables

Do not commit `.env` files. Templates are provided in [.env.example](.env.example) and [frontend/.env.example](frontend/.env.example).

| Variable | Scope | Purpose | Default |
| --- | --- | --- | --- |
| `CLOUDFLARE_ACCOUNT_ID` | Backend | Cloudflare account ID for Workers AI | empty |
| `CLOUDFLARE_API_TOKEN` | Backend | Cloudflare API token with Workers AI permission | empty |
| `GEMINI_API_KEY` | Backend | Google AI Studio key for text intent planning | empty |
| `GEMINI_TEXT_MODEL` | Backend | Gemini text model ID | `gemini-3.5-flash-lite` |
| `ENABLE_PAID_IMAGE_PROVIDERS` | Backend | Enables optional fal.ai / Gemini image adapters when `true` | `false` |
| `FAL_KEY` | Backend | Optional fal.ai key (unused unless paid providers enabled) | empty |
| `DATABASE_URL` | Backend | PostgreSQL URL or SQLite path | `sqlite:///./studioagent.db` (`sqlite:////tmp/studioagent.db` on Render) |
| `REDIS_URL` | Backend | Redis connection URL (falls back to memory if unreachable) | `redis://localhost:6379/0` |
| `CORS_ORIGINS` | Backend | Comma-separated allowed frontend origins | `http://localhost:3000` |
| `APP_ACCESS_TOKEN` | Backend | Required `X-Access-Token` header for generation/delete when set | empty |
| `DAILY_GENERATION_LIMIT` | Backend | Daily cap on non-cached generations | `25` |
| `RATE_LIMIT_PER_MINUTE` | Backend | Per-IP generation requests per minute | `4` |
| `DAILY_BUDGET_USD` | Backend | Daily estimated spend cap | `2.00` |
| `MAX_COST_PER_REQUEST_USD` | Backend | Per-request estimated cost cap | `0.10` |
| `MAX_RETRIES` | Backend | Bounded retry limit (capped at 2) | `2` |
| `NEXT_PUBLIC_API_URL` | Frontend | Public backend API base URL | `http://localhost:8000` |

## Deployment Architecture

- **Frontend**: Hosted on Vercel from `frontend/` (`NEXT_PUBLIC_API_URL=https://studioagent-ai-backend.onrender.com`).
- **Backend**: Hosted on Render as a Docker web service built from `backend/Dockerfile` (`uvicorn app.asgi:app --host 0.0.0.0 --port ${PORT:-8000}`, health check `/health`).
- **Actual Production Storage & Cache**: The live free-tier Render deployment currently runs on **SQLite** (`/tmp/studioagent.db`, ephemeral across container restarts) and the **in-memory cache/rate-limit fallback**, as verified by `GET /health` (`"database":{"ok":true,"dialect":"sqlite"},"redis":{"ok":false,"backend":"memory"}`).
- **PostgreSQL & Redis Support**: SQLAlchemy (`psycopg`) and `redis-py` integrations are implemented, wired in `docker-compose.yml` and `render.yaml`, and tested locally with SQLite and `fakeredis`, but are not provisioned on the current free-tier production instance.

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for deployment commands and [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) for current verification status.

## Current Limitations

- **Ephemeral production persistence**: SQLite on Render's `/tmp` filesystem resets on container restarts; attach a managed PostgreSQL instance and object storage (S3/R2) for durable production history.
- **Single-process execution & cache**: Background jobs and the in-memory cache fallback run inside the API process; horizontal scaling requires Redis and an external worker queue.
- **Gemini regional availability**: Some cloud hosting regions return `FAILED_PRECONDITION` from the Gemini API; the agent automatically falls back to its heuristic planner when this occurs.
- **Cold starts & free-tier quotas**: Render free web services spin down after inactivity, and Cloudflare Workers AI free tier is subject to daily neuron limits.
- **No user accounts or migrations**: Access control uses a shared `APP_ACCESS_TOKEN`, and tables are created via SQLAlchemy `create_all` rather than Alembic migrations.
