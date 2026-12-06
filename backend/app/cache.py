"""Redis integration with an explicit in-memory fallback for local development."""
import json
import logging
import time
from typing import Any

import redis

logger = logging.getLogger(__name__)


class Store:
    """Key-value store for job state, cache entries and rate limit counters.

    Uses Redis when reachable. Falls back to a process-local dict and reports
    backend='memory' so the fallback is never silent.
    """

    def __init__(self, url: str, client: redis.Redis | None = None):
        self.url = url
        self.backend = "memory"
        self._mem: dict[str, tuple[float | None, str]] = {}
        self._client: redis.Redis | None = None
        try:
            candidate = client or redis.Redis.from_url(url, socket_connect_timeout=1.5, socket_timeout=1.5, decode_responses=True)
            candidate.ping()
            self._client = candidate
            self.backend = "redis"
        except Exception as exc:  # noqa: BLE001
            logger.warning("Redis unavailable, using in-memory store: %s", exc)

    def ping(self) -> bool:
        if self._client is None:
            return False
        try:
            return bool(self._client.ping())
        except Exception:  # noqa: BLE001
            return False

    def _mem_get(self, key: str) -> str | None:
        item = self._mem.get(key)
        if not item:
            return None
        exp, val = item
        if exp is not None and exp < time.time():
            self._mem.pop(key, None)
            return None
        return val

    def set_json(self, key: str, value: Any, ttl: int | None = None) -> None:
        raw = json.dumps(value, default=str)
        if self._client is not None:
            self._client.set(key, raw, ex=ttl)
        else:
            self._mem[key] = (time.time() + ttl if ttl else None, raw)

    def get_json(self, key: str) -> Any | None:
        raw = self._client.get(key) if self._client is not None else self._mem_get(key)
        return json.loads(raw) if raw else None

    def delete(self, key: str) -> None:
        if self._client is not None:
            self._client.delete(key)
        else:
            self._mem.pop(key, None)

    def incr_with_ttl(self, key: str, ttl: int) -> int:
        if self._client is not None:
            pipe = self._client.pipeline()
            pipe.incr(key)
            pipe.expire(key, ttl, nx=True)
            return int(pipe.execute()[0])
        current = self._mem_get(key)
        count = int(current) + 1 if current else 1
        exp = self._mem[key][0] if key in self._mem else time.time() + ttl
        self._mem[key] = (exp, str(count))
        return count
