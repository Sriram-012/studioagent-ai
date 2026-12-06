# Project Status

Last updated: 2026-12-06. Another coding agent can resume from this file.

## Verified working (this machine, Windows, Python 3.14, Node 24)

- **Live Cloudflare Workers AI image generation & editing (`tests/test_live.py`)**: **2 passed in 16.30s** (zero paid API calls):
  - `test_live_text_to_image` (`@cf/black-forest-labs/flux-1-schnell`) PASSED.
  - `test_live_background_replace` (`@cf/black-forest-labs/flux-2-klein-4b`, multipart `input_image_0` auto-resized to <= 512x512) PASSED.
- **Full automated backend suite (`pytest --ignore=tests/test_live.py`)**: **28 passed** in 14.56s (agent routing, tool selection, bounded retries max 2, fallback, Cloudflare adapter/error handling, MCP stdio server tools, REST API lifecycle, SQLite CRUD/metrics, fakeredis cache/rate limits).
- **Live end-to-end browser verification (`http://localhost:3000` -> `http://localhost:8000`)**:
  - Generated a real 1024x1024 JPEG product image in 8.1 s through Gemini text planning (`gemini-3.5-flash-lite`) -> Cloudflare FLUX.1 Schnell (`cf_flux_schnell`, 3,655 ms) -> MCP `inspect_image` (1,278 ms) -> SQLite persistence.
  - Verified image render, Download/Accept/Reject controls, `$0.0000` estimated cost, Accept feedback (100% acceptance), History thumbnail and badge, Settings service statuses (`Cloudflare Workers AI: Connected`, `Gemini LLM: Connected`, `fal.ai: Not configured`), zero console errors, zero emojis.
- **Frontend checks**: `npm run lint` (`tsc --noEmit`) and `npm run build` pass.
- **Spending & public endpoint protection**: Paid image providers disabled by default (`ENABLE_PAID_IMAGE_PROVIDERS=false`), `DAILY_GENERATION_LIMIT=25`, `RATE_LIMIT_PER_MINUTE=4`, `APP_ACCESS_TOKEN` supported for public deployments, `backend/.env` and `backend/studioagent.db` excluded by `.gitignore`.

## Remaining blockers (deployment only)

- **GitHub remote & free-tier cloud deployment**: No GitHub remote is configured yet. Push `main` to GitHub, deploy backend on Render (`render.yaml`, setting `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `GEMINI_API_KEY`, `APP_ACCESS_TOKEN`, `CORS_ORIGINS`), and deploy `frontend/` on Vercel (`NEXT_PUBLIC_API_URL`) per `docs/DEPLOYMENT.md`.
- **PostgreSQL and real Redis runtime check**: Docker is not installed locally; verify PostgreSQL and Redis together on Render or a Docker-enabled host.
