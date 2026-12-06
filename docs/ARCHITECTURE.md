# Architecture

```mermaid
flowchart TB
  subgraph Client
    UI[Next.js app: workspace, history, settings]
  end
  subgraph Backend[FastAPI service]
    REST[REST layer: validation, auth token, rate limit, budget]
    SVC[Job service]
    subgraph Graph[LangGraph agent]
      V[validate_request] --> U[understand_intent]
      U --> P[create_plan] --> S[select_tool] --> E[execute_tool]
      E --> VO[validate_output]
      E -.recoverable.-> R[retry]
      VO -.invalid.-> R
      R --> E
      E -.exhausted.-> FB[fallback] --> E
      VO --> F[finalize]
      E --> X[fail]
      V --> X
      S --> X
    end
    MCPC[MCP client]
  end
  MCPS[MCP server: inspect, resize, convert]
  PG[(PostgreSQL)]
  RD[(Redis)]
  FAL[fal.ai]
  GEM[Gemini]
  UI --> REST --> SVC --> Graph
  Graph --> MCPC -->|stdio| MCPS
  Graph --> FAL
  Graph --> GEM
  SVC --> PG
  SVC --> RD
```

## Request flow

1. `POST /api/generations` validates input synchronously (400, 413, 415), checks provider configuration (503), token (401), rate limit (429) and daily budget (402), then returns 202 with a job id.
2. The job runs the LangGraph workflow in the API process. Each node appends a timeline entry; progress is written to Redis.
3. On completion the generation record, output image, cost, latency, retries and timeline are written to PostgreSQL.
4. The frontend polls `GET /api/jobs/{id}` and then loads the generation.

## Agent graph and bounds

- State is a typed dictionary (`AgentState`). The timeline uses an append reducer.
- Intent: Gemini returns JSON; invalid or unavailable output falls back to a labelled heuristic. Hard rules override the LLM (no image means text-to-image).
- Selection: eligible tools are filtered by task, configured provider and per-request cost cap, ranked by quality mode tier. The first is primary; the first tool from a different provider is the fallback.
- Retries: only recoverable errors (timeouts, 408, 429, 5xx, invalid output) retry, at most two times (`MAX_RETRIES`, hard cap 2).
- Fallback: used at most once, never after a credential error, and without further retries.
- Worst case is four provider executions. LangGraph `recursion_limit` is 25 as a second guard. Every path ends at `finalize` or `fail`, which connect to END.

## MCP

`app/mcp_server/server.py` (FastMCP, stdio) exposes `inspect_image`, `resize_image`, `convert_image`. `app/mcp_client.py` opens a real stdio session using the MCP SDK. The agent calls `inspect_image` for the input and for each output; the image download endpoint calls `convert_image` when a format is requested. Tools validate size, decode safely with Pillow and limit pixel counts.

## Provider adapters

`ImageProvider` defines `is_configured()` and `run()`. `FalProvider` calls `fal.run` endpoints; `GeminiProvider` uses `google-genai` for JSON intent output and image generation. The `TOOLS` registry maps model names to tasks, tiers and estimated cost.

## Data model

- `generations`: prompt, refined prompt, task, status, provider, model, cost, latency, retries, fallback flag, cache flag, plan, timeline, images.
- `feedback`: generation id, accepted flag, optional comment.

## Redis usage

- `job:{id}`: job state with TTL.
- `gen_cache:{sha256}`: maps an identical request to a stored generation.
- `rate:{ip}`: per-minute counters.

If Redis is unreachable the store reports `backend: memory`, visible in `/health`.

## Security

API keys exist only in backend environment variables. Uploads are limited by size, magic bytes and decoded dimensions. CORS is restricted to configured origins. An optional access token guards spending endpoints.
