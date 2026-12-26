"""Sliding-window rate limits stored in SQLite, so they survive restarts."""
from fastapi import HTTPException

from .db import now, tx


def hit(key: str, limit: int, window_s: int) -> None:
    """Record one event for `key`; raise 429 if the window already holds `limit` events."""
    t = now()
    with tx() as c:
        n = c.execute("SELECT COUNT(*) FROM rate_events WHERE key = ? AND at > ?", (key, t - window_s)).fetchone()[0]
        if n >= limit:
            oldest = c.execute("SELECT MIN(at) FROM rate_events WHERE key = ? AND at > ?", (key, t - window_s)).fetchone()[0]
            retry = max(1, (oldest or t) + window_s - t)
            raise HTTPException(429, detail="Too many attempts. Please wait and try again.",
                                headers={"Retry-After": str(retry)})
        c.execute("INSERT INTO rate_events (key, at) VALUES (?, ?)", (key, t))
