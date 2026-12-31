"""E7 R3: per-host request rate and concurrency, and one global bandwidth bucket (bytes per second)."""
from __future__ import annotations

import asyncio
import time


class RateLimiter:
    """At most `rate` starts per second, spaced evenly."""

    def __init__(self, rate: float, clock=time.monotonic, sleep=asyncio.sleep):
        self.interval = 1.0 / max(rate, 0.01)
        self._next = 0.0
        self._lock = asyncio.Lock()
        self._clock, self._sleep = clock, sleep

    async def acquire(self) -> None:
        async with self._lock:
            now = self._clock()
            wait = self._next - now
            self._next = max(now, self._next) + self.interval
        if wait > 0:
            await self._sleep(wait)


class ByteBucket:
    """Token bucket in bytes: `rate` bytes/s refill, at most one second of burst."""

    def __init__(self, rate: int, clock=time.monotonic, sleep=asyncio.sleep):
        self.rate = max(int(rate), 1)
        self.tokens = float(self.rate)
        self._last = clock()
        self._lock = asyncio.Lock()
        self._clock, self._sleep = clock, sleep

    async def consume(self, n: int) -> None:
        async with self._lock:
            now = self._clock()
            self.tokens = min(self.rate, self.tokens + (now - self._last) * self.rate)
            self._last = now
            self.tokens -= n
            wait = -self.tokens / self.rate if self.tokens < 0 else 0
        if wait > 0:
            await self._sleep(wait)


class HostThrottle:
    def __init__(self, rate: float, concurrency: int):
        self.limiter = RateLimiter(rate)
        self.slots = asyncio.Semaphore(concurrency)
