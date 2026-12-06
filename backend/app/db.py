"""SQLAlchemy models and session management (PostgreSQL primary, SQLite fallback)."""
import logging
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    create_engine,
)
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, deferred, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return uuid.uuid4().hex


class Base(DeclarativeBase):
    pass


class Generation(Base):
    __tablename__ = "generations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    prompt: Mapped[str] = mapped_column(Text)
    refined_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    preset: Mapped[str | None] = mapped_column(String(64), nullable=True)
    task_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="running", index=True)
    provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    cost_is_estimated: Mapped[bool] = mapped_column(Boolean, default=True)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    retries: Mapped[int] = mapped_column(Integer, default=0)
    fallback_used: Mapped[bool] = mapped_column(Boolean, default=False)
    cache_hit: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    plan: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    timeline: Mapped[list | None] = mapped_column(JSON, nullable=True)
    input_mime: Mapped[str | None] = mapped_column(String(64), nullable=True)
    output_mime: Mapped[str | None] = mapped_column(String(64), nullable=True)
    input_image: Mapped[bytes | None] = deferred(mapped_column(LargeBinary, nullable=True))
    output_image: Mapped[bytes | None] = deferred(mapped_column(LargeBinary, nullable=True))


class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    generation_id: Mapped[str] = mapped_column(ForeignKey("generations.id", ondelete="CASCADE"), index=True)
    accepted: Mapped[bool] = mapped_column(Boolean)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


_engine = None
_SessionLocal: sessionmaker[Session] | None = None


def _prepare_sqlite_url(database_url: str) -> str:
    """Ensure SQLite parent directory exists and is writable; fall back to system temp dir if not."""
    if ":memory:" in database_url:
        return database_url
    parsed = make_url(database_url)
    db_path = Path(parsed.database or "studioagent.db")
    if not db_path.is_absolute():
        db_path = Path.cwd() / db_path
    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        if not os.access(db_path.parent, os.W_OK):
            raise PermissionError(f"Directory not writable: {db_path.parent}")
        return f"sqlite:///{db_path.as_posix()}"
    except OSError as exc:
        fallback = Path(tempfile.gettempdir()) / db_path.name
        fallback.parent.mkdir(parents=True, exist_ok=True)
        logger.warning("SQLite path %s is not writable (%s); falling back to %s", db_path, exc, fallback)
        return f"sqlite:///{fallback.as_posix()}"


def init_engine(database_url: str):
    """Create the engine and tables. Safe to call multiple times for the same URL."""
    global _engine, _SessionLocal
    database_url = (database_url or "").strip()
    if not database_url:
        database_url = f"sqlite:///{(Path(tempfile.gettempdir()) / 'studioagent.db').as_posix()}"
    kwargs: dict = {"pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        database_url = _prepare_sqlite_url(database_url)
        kwargs = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in database_url:
            kwargs["poolclass"] = StaticPool
        logger.info("Initialising SQLite database at %s", database_url)
    elif database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
    elif database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    _engine = create_engine(database_url, **kwargs)
    _SessionLocal = sessionmaker(_engine, expire_on_commit=False)
    Base.metadata.create_all(_engine)
    return _engine


def get_engine():
    return _engine


def session_scope() -> Session:
    if _SessionLocal is None:
        raise RuntimeError("Database not initialised")
    return _SessionLocal()
