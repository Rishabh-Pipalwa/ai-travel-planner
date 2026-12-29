"""Key/value cache and counters. Redis when REDIS_URL is set, otherwise in-process (dev/test)."""
from __future__ import annotations

import json
import threading
import time
from typing import Any

from app.config import settings


class MemoryCache:
    def __init__(self) -> None:
        self._data: dict[str, tuple[float, str]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            item = self._data.get(key)
            if not item:
                return None
            expires, raw = item
            if expires and expires < time.time():
                del self._data[key]
                return None
            return json.loads(raw)

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        with self._lock:
            self._data[key] = ((time.time() + ttl) if ttl else 0.0, json.dumps(value))

    def incr(self, key: str, ttl: int) -> int:
        with self._lock:
            item = self._data.get(key)
            now = time.time()
            if item and item[0] > now:
                value = int(json.loads(item[1])) + 1
                self._data[key] = (item[0], json.dumps(value))
                return value
            self._data[key] = (now + ttl, json.dumps(1))
            return 1

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


class RedisCache:
    def __init__(self, url: str) -> None:
        import redis

        self._r = redis.Redis.from_url(url, decode_responses=True, socket_timeout=2)

    def get(self, key: str) -> Any | None:
        raw = self._r.get(key)
        return json.loads(raw) if raw is not None else None

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        self._r.set(key, json.dumps(value), ex=ttl)

    def incr(self, key: str, ttl: int) -> int:
        pipe = self._r.pipeline()
        pipe.incr(key)
        pipe.expire(key, ttl, nx=True)
        return int(pipe.execute()[0])

    def clear(self) -> None:  # pragma: no cover - only used by tests on memory cache
        self._r.flushdb()


cache: MemoryCache | RedisCache = RedisCache(settings.redis_url) if settings.redis_url \
    else MemoryCache()
