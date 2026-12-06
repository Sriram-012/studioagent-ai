"""Application services: job orchestration, persistence, metrics and spending controls."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select

from .agent.graph import AgentDeps, run_agent
from .config import Settings
from .cache import Store
from .db import Feedback, Generation, session_scope
from .logging_setup import log_event

logger = logging.getLogger(__name__)


def cache_key(prompt: str, preset: str | None, mode: str, image: bytes | None) -> str:
    digest = hashlib.sha256()
    digest.update(prompt.strip().lower().encode())
    digest.update(b"|" + (preset or "").encode() + b"|" + mode.encode() + b"|")
    digest.update(hashlib.sha256(image).digest() if image else b"none")
    return "gen_cache:" + digest.hexdigest()


def spent_today() -> float:
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    with session_scope() as db:
        total = db.scalar(select(func.coalesce(func.sum(Generation.cost_usd), 0.0)).where(
            Generation.created_at >= start))
    return float(total or 0.0)


def generations_today() -> int:
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    with session_scope() as db:
        count = db.scalar(select(func.count(Generation.id)).where(
            Generation.created_at >= start, Generation.cache_hit.is_(False)))
    return int(count or 0)


def serialize_generation(g: Generation) -> dict:
    return {
        "id": g.id, "created_at": g.created_at.isoformat(), "prompt": g.prompt, "refined_prompt": g.refined_prompt,
        "preset": g.preset, "task_type": g.task_type, "status": g.status, "provider": g.provider, "model": g.model,
        "cost_usd": round(g.cost_usd or 0.0, 6), "cost_is_estimated": g.cost_is_estimated,
        "latency_ms": g.latency_ms, "retries": g.retries, "fallback_used": g.fallback_used,
        "cache_hit": g.cache_hit, "error": g.error, "plan": g.plan, "timeline": g.timeline,
        "has_output": g.output_mime is not None and g.status == "success",
    }


def job_key(job_id: str) -> str:
    return f"job:{job_id}"


def create_job(store: Store, settings: Settings) -> str:
    job_id = uuid.uuid4().hex
    store.set_json(job_key(job_id), {"id": job_id, "status": "queued", "timeline": [], "generation_id": None,
                                     "error": None, "error_code": None}, settings.job_ttl_seconds)
    return job_id


def _update_job(store: Store, settings: Settings, job_id: str, **fields) -> None:
    job = store.get_json(job_key(job_id)) or {"id": job_id}
    job.update(fields)
    store.set_json(job_key(job_id), job, settings.job_ttl_seconds)


async def run_job(job_id: str, *, settings: Settings, store: Store, providers: dict, mcp, prompt: str,
                  preset: str | None, quality_mode: str, image: bytes | None, image_mime: str | None) -> None:
    gen_id = uuid.uuid4().hex
    key = cache_key(prompt, preset, quality_mode, image)

    def _create_row() -> None:
        with session_scope() as db:
            db.add(Generation(id=gen_id, prompt=prompt, preset=preset, status="running", input_image=image,
                              input_mime=image_mime))
            db.commit()

    await asyncio.to_thread(_create_row)
    _update_job(store, settings, job_id, status="running", generation_id=gen_id)

    # Cache lookup: identical successful requests are served without new spend.
    cached_id = store.get_json(key)
    if cached_id:
        def _copy_cached() -> bool:
            with session_scope() as db:
                src = db.get(Generation, cached_id)
                row = db.get(Generation, gen_id)
                if not src or src.status != "success" or not src.output_image:
                    return False
                row.status, row.output_image, row.output_mime = "success", src.output_image, src.output_mime
                row.refined_prompt, row.task_type, row.provider = src.refined_prompt, src.task_type, src.provider
                row.model, row.cost_usd, row.cache_hit, row.latency_ms = src.model, 0.0, True, 0
                row.plan = src.plan
                row.timeline = [{"node": "cache", "label": "Served from Redis cache", "status": "ok",
                                 "duration_ms": 0, "detail": f"Reused result of generation {src.id}"}]
                db.commit()
                return True

        if await asyncio.to_thread(_copy_cached):
            _update_job(store, settings, job_id, status="success", error=None, cache_hit=True,
                        timeline=[{"node": "cache", "label": "Served from Redis cache", "status": "ok",
                                   "duration_ms": 0, "detail": "Identical request found"}])
            return

    progress: list[dict] = []

    async def on_step(entry: dict) -> None:
        progress.append(entry)
        _update_job(store, settings, job_id, timeline=list(progress))

    deps = AgentDeps(settings=settings, providers=providers, mcp=mcp, spent_today=spent_today, on_step=on_step)
    try:
        final = await run_agent(deps, {"job_id": job_id, "prompt": prompt, "preset": preset,
                                       "quality_mode": quality_mode, "image": image, "image_mime": image_mime})
    except Exception as exc:  # noqa: BLE001
        logger.exception("Agent crashed")
        final = {"status": "failed", "error": f"Internal agent error: {type(exc).__name__}",
                 "error_code": "internal_error", "timeline": progress, "latency_ms": 0}

    success = final.get("status") == "success"

    def _persist() -> None:
        with session_scope() as db:
            row = db.get(Generation, gen_id)
            row.status = "success" if success else "failed"
            row.refined_prompt = final.get("refined_prompt")
            row.task_type = final.get("task_type")
            row.provider, row.model = final.get("provider_used"), final.get("model_used")
            row.cost_usd = float(final.get("cost_usd", 0.0)) if success or final.get("cost_usd") else 0.0
            row.cost_is_estimated = bool(final.get("cost_is_estimated", True))
            row.latency_ms = int(final.get("latency_ms", 0))
            row.retries = int(final.get("retries", 0))
            row.fallback_used = bool(final.get("fallback_used", False))
            row.error = None if success else final.get("error")
            row.plan = final.get("plan")
            row.timeline = final.get("timeline")
            if success:
                row.output_image, row.output_mime = final["output"], final.get("output_mime", "image/png")
            db.commit()

    await asyncio.to_thread(_persist)
    if success:
        store.set_json(key, gen_id, 24 * 3600)
    log_event(logger, "generation_finished", generation_id=gen_id, status=final.get("status"),
              latency_ms=final.get("latency_ms"), cost_usd=final.get("cost_usd"), retries=final.get("retries"),
              fallback=final.get("fallback_used"))
    _update_job(store, settings, job_id, status="success" if success else "failed", error=final.get("error"),
                error_code=final.get("error_code"), timeline=final.get("timeline"))


def compute_metrics() -> dict:
    with session_scope() as db:
        total = db.scalar(select(func.count(Generation.id)).where(Generation.status != "running")) or 0
        success = db.scalar(select(func.count(Generation.id)).where(Generation.status == "success")) or 0
        avg_latency = db.scalar(select(func.avg(Generation.latency_ms)).where(Generation.status == "success"))
        cost = db.scalar(select(func.coalesce(func.sum(Generation.cost_usd), 0.0))) or 0.0
        retries = db.scalar(select(func.coalesce(func.sum(Generation.retries), 0))) or 0
        fallbacks = db.scalar(select(func.count(Generation.id)).where(Generation.fallback_used.is_(True))) or 0
        accepted = db.scalar(select(func.count(Feedback.id)).where(Feedback.accepted.is_(True))) or 0
        rejected = db.scalar(select(func.count(Feedback.id)).where(Feedback.accepted.is_(False))) or 0
    rated = accepted + rejected
    return {
        "total_generations": total, "successful": success, "failed": total - success,
        "task_success_rate": round(success / total, 4) if total else None,
        "avg_latency_ms": round(float(avg_latency)) if avg_latency is not None else None,
        "total_cost_usd": round(float(cost), 6), "cost_is_estimated": True,
        "total_retries": int(retries), "fallback_count": fallbacks,
        "feedback_accepted": accepted, "feedback_rejected": rejected,
        "acceptance_rate": round(accepted / rated, 4) if rated else None,
    }
