import json
import logging
import time
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class CacheService:
    """Redis-backed cache with structured keys and graceful in-memory fallback."""

    def __init__(self) -> None:
        self._redis = None
        self._memory: dict[str, tuple[float, str]] = {}
        self._init_redis()

    def _init_redis(self) -> None:
        settings = get_settings()
        try:
            import redis

            client = redis.Redis.from_url(
                settings.REDIS_URL,
                decode_responses=True,
                socket_connect_timeout=1.0,
                socket_timeout=1.0,
            )
            client.ping()
            self._redis = client
        except Exception:
            self._redis = None

    @property
    def backend_name(self) -> str:
        return "redis" if self._redis is not None else "memory_fallback"

    def is_redis_healthy(self) -> bool:
        if self._redis is None:
            return False
        try:
            return bool(self._redis.ping())
        except Exception:
            self._redis = None
            return False

    def build_key(self, namespace: str, **parts: Any) -> str:
        ordered = ":".join(f"{k}={parts[k]}" for k in sorted(parts.keys()) if parts[k] is not None)
        return f"geosense:{namespace}:{ordered}"

    def get_json(self, key: str) -> Any | None:
        if self._redis is not None:
            try:
                raw = self._redis.get(key)
                return json.loads(raw) if raw else None
            except Exception:
                self._redis = None
        item = self._memory.get(key)
        if not item:
            return None
        expires_at, raw = item
        if time.time() > expires_at:
            self._memory.pop(key, None)
            return None
        return json.loads(raw)

    def set_json(self, key: str, value: Any, ttl_seconds: int = 300) -> None:
        raw = json.dumps(value, default=str)
        if self._redis is not None:
            try:
                self._redis.setex(key, ttl_seconds, raw)
                return
            except Exception:
                self._redis = None
        self._memory[key] = (time.time() + ttl_seconds, raw)

    def invalidate_prefix(self, prefix: str) -> int:
        full_prefix = f"geosense:{prefix}" if not prefix.startswith("geosense:") else prefix
        deleted = 0
        if self._redis is not None:
            try:
                keys = list(self._redis.scan_iter(match=f"{full_prefix}*"))
                if keys:
                    deleted += int(self._redis.delete(*keys))
            except Exception:
                self._redis = None
        mem_keys = [k for k in list(self._memory.keys()) if k.startswith(full_prefix)]
        for k in mem_keys:
            self._memory.pop(k, None)
            deleted += 1
        return deleted

    def flush_all(self) -> int:
        return self.invalidate_prefix("geosense:")


cache_service = CacheService()
