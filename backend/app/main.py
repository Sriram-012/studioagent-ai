"""FastAPI application: REST API for StudioAgent AI."""
from __future__ import annotations

import asyncio
import base64
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from . import services
from .agent.state import RequestValidationError, validate_request
from .cache import Store
from .config import Settings, get_settings
from .db import Feedback, Generation, get_engine, init_engine, session_scope
from .logging_setup import configure_logging
from .mcp_client import MCPImageClient
from .presets import PRESETS
from .providers import build_providers
from .providers.base import TOOLS

logger = logging.getLogger(__name__)

STATUS_FOR_CODE = {"validation_error": 400, "payload_too_large": 413, "unsupported_media_type": 415}


class FeedbackIn(BaseModel):
    accepted: bool
    comment: str | None = Field(default=None, max_length=500)


def create_app(settings: Settings | None = None, store: Store | None = None, providers: dict | None = None,
               mcp=None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if get_engine() is None or settings.database_url != getattr(app.state, "db_url", None):
            init_engine(settings.database_url)
            app.state.db_url = settings.database_url
        yield

    app = FastAPI(title="StudioAgent AI", version="1.0.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_methods=["GET", "POST", "DELETE"],
                       allow_headers=["Content-Type", "X-Access-Token"], expose_headers=["Content-Disposition"])
    app.state.settings = settings
    app.state.store = store or Store(settings.redis_url)
    app.state.providers = providers or build_providers(settings)
    app.state.mcp = mcp or MCPImageClient()
    app.state.tasks = set()
    init_engine(settings.database_url)
    app.state.db_url = settings.database_url

    @app.exception_handler(HTTPException)
    async def http_exc(_: Request, exc: HTTPException):
        detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "message": str(exc.detail)}
        return JSONResponse(status_code=exc.status_code, content={"error": detail})

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception):
        logger.exception("Unhandled error")
        return JSONResponse(status_code=500, content={"error": {"code": "internal_error", "message": "Internal server error"}})

    def err(status: int, code: str, message: str) -> HTTPException:
        return HTTPException(status_code=status, detail={"code": code, "message": message})

    def check_token(request: Request) -> None:
        if settings.app_access_token and request.headers.get("X-Access-Token") != settings.app_access_token:
            raise err(401, "unauthorized", "A valid X-Access-Token header is required")

    def configured() -> dict[str, bool]:
        return {n: p.is_configured() for n, p in app.state.providers.items()}

    def configured_image() -> dict[str, bool]:
        return {n: p.is_image_configured() for n, p in app.state.providers.items()}

    @app.get("/health")
    def health():
        db_ok = True
        try:
            with session_scope() as db:
                db.execute(select(1))
        except Exception:  # noqa: BLE001
            db_ok = False
        redis_ok = app.state.store.ping()
        return {
            "status": "ok" if db_ok else "degraded",
            "database": {"ok": db_ok, "dialect": get_engine().dialect.name},
            "redis": {"ok": redis_ok, "backend": app.state.store.backend},
            "providers": configured(),
        }

    @app.get("/api/config")
    def config():
        spent = services.spent_today()
        gen_today = services.generations_today()
        prov = configured()
        img_prov = configured_image()
        return {
            "providers": prov,
            "image_providers": img_prov,
            "generation_enabled": any(img_prov.values()),
            "llm_enabled": prov.get("gemini", False),
            "access_token_required": bool(settings.app_access_token),
            "limits": {"max_upload_mb": settings.max_upload_mb, "max_prompt_chars": settings.max_prompt_chars,
                       "daily_budget_usd": settings.daily_budget_usd, "spent_today_usd": round(spent, 6),
                       "daily_generation_limit": settings.daily_generation_limit, "generations_today": gen_today,
                       "max_cost_per_request_usd": settings.max_cost_per_request_usd,
                       "max_retries": settings.max_retries},
            "presets": [{"id": p.id, "label": p.label, "description": p.description} for p in PRESETS.values()],
            "tools": [{"name": t.name, "provider": t.provider, "tasks": list(t.tasks), "tier": t.tier,
                       "est_cost_usd": t.est_cost_usd, "available": img_prov.get(t.provider, False)} for t in TOOLS],
            "cost_note": "Cloudflare Workers AI runs on the free tier ($0.00 estimated within daily neuron limits). Paid provider costs are estimates if enabled.",
        }

    @app.post("/api/generations", status_code=202)
    async def create_generation(request: Request, prompt: str = Form(""), preset: str | None = Form(None),
                                quality_mode: str = Form("balanced"), image: UploadFile | None = File(None)):
        check_token(request)
        if not any(configured_image().values()):
            raise err(503, "configuration_required",
                      "No image provider configured. Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN on the server.")
        preset = preset or None
        data: bytes | None = None
        if image is not None and image.filename:
            data = await image.read(settings.max_upload_bytes + 1)
        try:
            mime = validate_request(prompt, data, preset, quality_mode, settings)
        except RequestValidationError as exc:
            raise err(STATUS_FOR_CODE.get(exc.code, 400), exc.code, str(exc)) from exc
        ip = request.client.host if request.client else "unknown"
        if app.state.store.incr_with_ttl(f"rate:{ip}", 60) > settings.rate_limit_per_minute:
            raise err(429, "rate_limited", "Too many generation requests. Try again in a minute.")
        if services.generations_today() >= settings.daily_generation_limit:
            raise err(429, "quota_exceeded",
                      f"Daily free-tier generation limit of {settings.daily_generation_limit} reached")
        if services.spent_today() >= settings.daily_budget_usd:
            raise err(402, "budget_exceeded", f"Daily budget of ${settings.daily_budget_usd:.2f} reached")
        job_id = services.create_job(app.state.store, settings)
        task = asyncio.create_task(services.run_job(
            job_id, settings=settings, store=app.state.store, providers=app.state.providers, mcp=app.state.mcp,
            prompt=prompt.strip(), preset=preset, quality_mode=quality_mode, image=data, image_mime=mime))
        app.state.tasks.add(task)
        task.add_done_callback(app.state.tasks.discard)
        return {"job_id": job_id}

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str):
        job = app.state.store.get_json(services.job_key(job_id))
        if not job:
            raise err(404, "not_found", "Job not found or expired")
        return job

    @app.get("/api/generations")
    def list_generations(limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0)):
        with session_scope() as db:
            rows = db.scalars(select(Generation).order_by(Generation.created_at.desc()).limit(limit).offset(offset)).all()
            fb = {f.generation_id: f.accepted for f in db.scalars(
                select(Feedback).where(Feedback.generation_id.in_([r.id for r in rows]))).all()}
            return {"items": [{**services.serialize_generation(r), "accepted": fb.get(r.id)} for r in rows]}

    @app.get("/api/generations/{gen_id}")
    def get_generation(gen_id: str):
        with session_scope() as db:
            row = db.get(Generation, gen_id)
            if not row:
                raise err(404, "not_found", "Generation not found")
            fb = db.scalars(select(Feedback).where(Feedback.generation_id == gen_id)
                            .order_by(Feedback.created_at.desc())).first()
            return {**services.serialize_generation(row), "accepted": fb.accepted if fb else None,
                    "has_input": row.input_mime is not None}

    @app.get("/api/generations/{gen_id}/image")
    async def get_image(gen_id: str, kind: str = Query("output", pattern="^(input|output)$"),
                        format: str | None = Query(None, pattern="^(png|jpeg|webp)$"), download: bool = False):
        with session_scope() as db:
            row = db.get(Generation, gen_id)
            if not row:
                raise err(404, "not_found", "Generation not found")
            data, mime = (row.output_image, row.output_mime) if kind == "output" else (row.input_image, row.input_mime)
        if not data:
            raise err(404, "not_found", f"No {kind} image stored for this generation")
        ext = (mime or "image/png").split("/")[1].replace("jpeg", "jpg")
        if format:
            try:
                res = await app.state.mcp.call("convert_image", {"image_base64": base64.b64encode(data).decode(),
                                                                 "format": format})
            except Exception as exc:  # noqa: BLE001
                raise err(502, "conversion_failed", f"MCP conversion failed: {str(exc)[:120]}") from exc
            data, mime, ext = base64.b64decode(res["image_base64"]), res["mime"], "jpg" if format == "jpeg" else format
        headers = {"Content-Disposition": f'attachment; filename="studioagent-{gen_id[:8]}.{ext}"'} if download else {}
        return Response(content=data, media_type=mime or "image/png", headers=headers)

    @app.post("/api/generations/{gen_id}/feedback", status_code=201)
    def submit_feedback(gen_id: str, body: FeedbackIn):
        with session_scope() as db:
            row = db.get(Generation, gen_id)
            if not row:
                raise err(404, "not_found", "Generation not found")
            if row.status != "success":
                raise err(409, "conflict", "Feedback is only accepted for successful generations")
            db.query(Feedback).filter(Feedback.generation_id == gen_id).delete()
            db.add(Feedback(generation_id=gen_id, accepted=body.accepted, comment=body.comment))
            db.commit()
        return {"generation_id": gen_id, "accepted": body.accepted}

    @app.delete("/api/generations/{gen_id}", status_code=204)
    def delete_generation(gen_id: str, request: Request):
        check_token(request)
        with session_scope() as db:
            row = db.get(Generation, gen_id)
            if not row:
                raise err(404, "not_found", "Generation not found")
            db.query(Feedback).filter(Feedback.generation_id == gen_id).delete()
            db.delete(row)
            db.commit()
        return Response(status_code=204)

    @app.get("/api/metrics")
    def metrics():
        return services.compute_metrics()

    return app
