# Interview Guide

Each technology is explained as What, Why, Where, How, in simple terms, with how it appears in this project.

## Python
- What: a general-purpose programming language.
- Why: the best ecosystem for AI libraries and quick API development.
- Where: the whole backend (`backend/app`).
- How: typed code, async functions for network calls, Pydantic for validation.

## FastAPI
- What: a Python web framework for building REST APIs.
- Why: fast, async, automatic validation and interactive docs at `/docs`.
- Where: `app/main.py` defines all endpoints.
- How: each route validates inputs (form fields, file uploads), returns correct status codes (400, 401, 402, 413, 415, 429, 503) and starts jobs as background tasks.

## REST APIs
- What: a convention where URLs are resources and HTTP verbs are actions.
- Why: simple, cacheable, understood by every client.
- Where: `/api/generations`, `/api/jobs/{id}`, `/api/metrics`.
- How: POST creates a generation and returns 202 with a job id; the frontend polls GET until done.

## LangGraph
- What: a library to build AI agents as a graph of steps with shared state.
- Why: retries, fallback and termination are explicit and testable instead of hidden in a loop.
- Where: `app/agent/graph.py`.
- How: nodes (validate, understand, plan, select tool, execute, validate output, retry, fallback, finalize, fail) connected by conditional edges. Retries are capped at two, fallback runs once, and a recursion limit adds a second safety net.

## Gemini LLM
- What: Google's multimodal language model.
- Why: it turns a casual user request into a precise image prompt and decides the task type.
- Where: `app/providers/gemini.py`, used by the intent node; also an image-generation fallback.
- How: the model is asked for JSON (`task_type`, `refined_prompt`). If it is unavailable the agent uses a labelled heuristic.

## Image generation APIs (fal.ai)
- What: hosted models such as FLUX and Bria exposed over HTTP.
- Why: real image generation and editing without running GPUs.
- Where: `app/providers/fal.py`.
- How: the adapter posts the prompt and the image as a data URI, downloads the result and reports estimated cost.

## Prompt engineering
- What: designing instructions so a model behaves reliably.
- Why: output quality depends heavily on prompt wording.
- Where: system prompt in `graph.py`, presets in `presets.py`.
- How: the system prompt constrains the output format; presets encode lighting, surface and camera details; the model must preserve the product.

## Multimodal AI
- What: models that work with more than one data type, here text and images.
- Why: sellers think in pictures and words together.
- Where: image-to-image editing and background replacement tools.
- How: image and prompt are sent together to the provider.

## MCP (Model Context Protocol)
- What: an open standard for exposing tools to AI applications.
- Why: tools become reusable and separate from agent code.
- Where: `app/mcp_server/server.py` and `app/mcp_client.py`.
- How: the server offers `inspect_image`, `resize_image`, `convert_image` over stdio. The agent opens a real MCP session to validate input and output images.

## PostgreSQL and SQL
- What: a relational database and its query language.
- Why: durable records and aggregate metrics such as acceptance rate.
- Where: `app/db.py`, `app/services.py`.
- How: SQLAlchemy models `generations` and `feedback`; metrics use `COUNT`, `AVG`, `SUM` queries. SQLite is a documented local fallback only.

## Redis
- What: an in-memory key-value store.
- Why: fast temporary data with expiry.
- Where: `app/cache.py`.
- How: job state (`job:{id}` with TTL), result cache for identical requests, per-IP rate limits. If Redis is down the app says so and uses memory.

## Docker
- What: packaging an app with its dependencies into a container.
- Why: identical runtime locally and in the cloud.
- Where: `Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`.
- How: Compose starts backend, frontend, PostgreSQL and Redis with health checks.

## Git and GitHub
- What: version control and its hosting service.
- Why: history, collaboration, and deployment triggers.
- Where: repository root, `.gitignore` excludes secrets.
- How: commit, push to GitHub; Render and Vercel deploy from it.

## Next.js and TypeScript
- What: a React framework, and JavaScript with types.
- Why: production-grade UI with fewer runtime errors.
- Where: `frontend/src`.
- How: a client-side workspace calls the REST API; types in `lib/api.ts` mirror backend responses.

## Tailwind CSS
- What: a utility-first CSS framework.
- Why: consistent design tokens and fast iteration.
- Where: `tailwind.config.js` holds the exact palette (#101216, #1C1F26, #6366F1, #818CF8).
- How: utility classes in components, a few shared component classes in `globals.css`.

## Lucide icons
- What: an open-source icon set.
- Why: consistent, lightweight icons and no emoji.
- Where: every component imports from `lucide-react`.
- How: icons are React components sized with a prop.

## Key talking points
- Cost control: per-request cap, daily budget, rate limit, cache, access token.
- Honesty: costs are labelled as estimates; missing keys produce a configuration state, never fake output.
- Reliability: bounded retries, one fallback, output validation through MCP.
- Metrics: acceptance rate is primary; latency, cost and success rate support it.
