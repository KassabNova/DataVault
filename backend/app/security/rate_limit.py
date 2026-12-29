"""Failed-login limiter (E0 R4.4): more than 5 failures for one IP or one
email in 15 minutes → 429 until the window passes. In memory: the app runs
as one process (E0 design)."""
import time
from collections import defaultdict, deque

WINDOW = 15 * 60
LIMIT = 5

_failures: dict[str, deque] = defaultdict(deque)


def _trim(key: str, now: float) -> deque:
    q = _failures[key]
    while q and now - q[0] > WINDOW:
        q.popleft()
    return q


def blocked(*keys: str) -> int:
    """Seconds until the earliest of `keys` unblocks; 0 if none is blocked."""
    now = time.monotonic()
    wait = 0
    for k in keys:
        q = _trim(k, now)
        if len(q) >= LIMIT:
            wait = max(wait, int(WINDOW - (now - q[0])) + 1)
    return wait


def record_failure(*keys: str) -> None:
    now = time.monotonic()
    for k in keys:
        _trim(k, now).append(now)


def clear(*keys: str) -> None:
    for k in keys:
        _failures.pop(k, None)


def reset_all() -> None:
    _failures.clear()
