"""Counting attempts: login lockout and public form limits.

A *fixed-window counter*: the first attempt starts a window (for example 15
minutes); each attempt adds 1; when the window ends the count disappears.

Redis is the normal store (`INCR` + `EXPIRE`), so every API process shares the
same counts. Unit tests use the in-memory store.

If Redis is unreachable we *allow* the request and log a warning: a broken
counter should not lock everyone out of their own workspace. Passwords are
still checked, and Argon2 keeps guessing slow.
"""

import logging
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

import redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Counter:
    count: int
    retry_after_seconds: int


class RateLimiter(Protocol):
    def increment(self, key: str, window_seconds: int) -> Counter: ...
    def peek(self, key: str) -> Counter: ...
    def reset(self, key: str) -> None: ...


class RedisRateLimiter:
    def __init__(self, url: str) -> None:
        self._client = redis.Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1)

    def increment(self, key: str, window_seconds: int) -> Counter:
        try:
            pipe = self._client.pipeline()
            pipe.incr(key)
            pipe.expire(key, window_seconds, nx=True)
            pipe.ttl(key)
            count, _, ttl = pipe.execute()
            return Counter(int(count), max(int(ttl), 0))
        except redis.RedisError:
            logger.warning("Rate limiter unavailable (Redis); allowing request")
            return Counter(0, 0)

    def peek(self, key: str) -> Counter:
        try:
            pipe = self._client.pipeline()
            pipe.get(key)
            pipe.ttl(key)
            value, ttl = pipe.execute()
            return Counter(int(value or 0), max(int(ttl), 0))
        except redis.RedisError:
            logger.warning("Rate limiter unavailable (Redis); allowing request")
            return Counter(0, 0)

    def reset(self, key: str) -> None:
        try:
            self._client.delete(key)
        except redis.RedisError:
            logger.warning("Rate limiter unavailable (Redis); could not reset %s", key)


class MemoryRateLimiter:
    """Same behaviour, kept in this process only (tests and single-process use)."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()

    def _current(self, key: str) -> tuple[int, float]:
        count, expires = self._data.get(key, (0, 0.0))
        if expires and expires <= time.monotonic():
            self._data.pop(key, None)
            return 0, 0.0
        return count, expires

    def increment(self, key: str, window_seconds: int) -> Counter:
        with self._lock:
            count, expires = self._current(key)
            if not expires:
                expires = time.monotonic() + window_seconds
            count += 1
            self._data[key] = (count, expires)
            return Counter(count, max(int(expires - time.monotonic()), 0))

    def peek(self, key: str) -> Counter:
        with self._lock:
            count, expires = self._current(key)
            return Counter(count, max(int(expires - time.monotonic()), 0) if expires else 0)

    def reset(self, key: str) -> None:
        with self._lock:
            self._data.pop(key, None)


@lru_cache
def get_rate_limiter() -> RateLimiter:
    settings = get_settings()
    if settings.rate_limit_backend == "memory":
        return MemoryRateLimiter()
    return RedisRateLimiter(settings.redis_url)
