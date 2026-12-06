# Product Design

## Customer problem

Small e-commerce sellers and content creators photograph products on phones in uncontrolled settings. Marketplace listings, ads and social posts need clean, consistent, professional imagery. Studio shoots and manual retouching cost time and money; general image tools require prompt expertise and give inconsistent results with no cost visibility.

## Target users

- Marketplace sellers (Shopify, Etsy, Amazon) with small catalogues.
- Social commerce creators who need frequent new scenes for the same product.
- Small agencies producing variant imagery for clients.

## User journey

1. Upload a product photo, or start with text only.
2. Choose a photography preset or write a natural-language instruction.
3. Pick a quality mode (fast, balanced, quality).
4. Watch the agent timeline: validation, intent, plan, tool selection, generation, output validation.
5. Compare before and after, download in the needed format.
6. Accept or reject the result. Review history, latency and cost.

## Metrics

Primary: user acceptance rate = accepted results / rated results.

Supporting:
- Cost per successful asset (estimated, labelled as such).
- Latency per run, measured end to end including retries.
- Task success rate = successful runs / completed runs.
- Guardrail: retries per run and fallback rate, which signal provider instability.

All metrics are computed from stored records with SQL aggregates (`GET /api/metrics`).

## Architecture choices

- LangGraph provides explicit state, conditional edges and termination, which keeps retries and fallback auditable and bounded.
- Gemini handles intent understanding and prompt refinement; if unavailable the agent uses a labelled heuristic.
- fal.ai supplies purpose-built models (FLUX, Bria background replacement); Gemini image generation is the cross-provider fallback.
- MCP exposes deterministic image utilities as reusable tools, separating safe local processing from model calls.
- PostgreSQL stores durable records; Redis stores short-lived job state, caching and rate limit counters.

## Cost-quality trade-offs

| Mode | Behaviour | Typical estimated cost |
| --- | --- | --- |
| Fast | Cheapest suitable model (FLUX schnell for text-to-image) | about 0.003 USD |
| Balanced | Purpose-built editors (FLUX image-to-image, Bria) | about 0.03 to 0.04 USD |
| Quality | Highest tier available (FLUX dev, Gemini image) | about 0.025 to 0.04 USD |

Identical requests are served from cache at zero cost. A per-request cost cap and a daily budget stop runaway spending.

## Failure scenarios

| Scenario | Handling |
| --- | --- |
| Missing credentials | 503 configuration_required; UI shows a notice; nothing simulated |
| Provider timeout or 5xx | Retry up to two times with backoff, then fallback provider |
| Provider rejects credentials | Not retried; reported as configuration_required |
| Output blank or too small | Treated as recoverable; retried, then fallback |
| Budget exceeded | Rejected before any spend (402 or failed run) |
| Redis down | In-memory fallback, reported in health and settings |
| MCP server failure | Run fails with explicit error rather than skipping validation |

## Scaling considerations

- Move agent execution to a worker queue (for example Redis-backed RQ or Celery) to decouple API latency from generation time.
- Store images in object storage with signed URLs; keep only keys in PostgreSQL.
- Pool MCP sessions instead of spawning a process per call.
- Per-user quotas and authentication replace the shared access token.
- Add provider-level circuit breakers and per-provider concurrency limits.
