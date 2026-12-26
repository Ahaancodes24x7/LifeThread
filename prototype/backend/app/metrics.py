"""Pilot metrics: anonymous daily counts, sent only by browsers whose user turned them on (off by default).

Stored: (day, event, count). Not stored: account id, session, device id, IP address, the graph, or any
amount. The endpoint does not read the session cookie. Counts under K_MIN are reported as "fewer than 5"
so a single person's activity can't be picked out of a quiet day.

The pilot's headline outcome, 30-day regret, is defined here but cannot be computed by LifeThread:
it needs free-look cancellations from SBI Life, reported back as an aggregate for visitors who arrived
through the Bridge link (utm_source=lifethread). No individual policy data ever comes to LifeThread.
"""
import time
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from .db import conn, tx

router = APIRouter(prefix="/api/metrics", tags=["metrics"])

SCHEMA = """
CREATE TABLE IF NOT EXISTS metric_counts (
  day TEXT NOT NULL,
  event TEXT NOT NULL,
  n INTEGER NOT NULL,
  PRIMARY KEY (day, event)
);
"""

EVENTS = {
    "story_read": "A story was read into cards",
    "cards_confirmed": "Cards were confirmed onto a graph",
    "mirror_viewed": "The Continuity Mirror was shown",
    "story_played": "A Promise Story was played",
    "story_heavy": "Someone pressed \"This feels heavy\"",
    "bridge_viewed": "The Protection Bridge was opened",
    "share_pack_made": "A Share pack was made",
    "handoff_opened": "The SBI Life link was opened",
    "circle_created": "A Care Circle was started",
    "pact_started": "A pact was started in a circle",
}
Event = Literal["story_read", "cards_confirmed", "mirror_viewed", "story_played", "story_heavy", "bridge_viewed",
                "share_pack_made", "handoff_opened", "circle_created", "pact_started"]
K_MIN = 5
DAILY_CAP = 100_000  # per event; stops a script from inflating the numbers without tracking anyone

FUNNEL = ["story_read", "cards_confirmed", "mirror_viewed", "bridge_viewed", "handoff_opened"]
REGRET = {
    "name": "30-day regret",
    "definition": ("Of the policies bought by visitors who arrived through the Bridge link, the share cancelled in the "
                   "free-look period or within 30 days of issue."),
    "why": "A sale that is regretted is a sign the Bridge pushed rather than informed. Lower is better; this, not sales, is the pilot's success test.",
    "needs": "An aggregate count from SBI Life for visitors with utm_source=lifethread. LifeThread cannot compute it alone.",
    "status": "not available in the prototype",
}

_ready = False


def _db():
    global _ready
    c = conn()
    if not _ready:
        c.executescript(SCHEMA)
        _ready = True
    return c


def _today() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


class EventIn(BaseModel):
    event: Event


@router.post("/event", status_code=204)
def record(body: EventIn) -> None:
    _db()
    with tx() as c:
        c.execute("INSERT INTO metric_counts (day, event, n) VALUES (?,?,1) "
                  "ON CONFLICT(day, event) DO UPDATE SET n = n + 1 WHERE n < ?", (_today(), body.event, DAILY_CAP))


def _show(n: int) -> int | str:
    return n if n >= K_MIN or n == 0 else "fewer than 5"


@router.get("/summary")
def summary(days: int = 30) -> dict:
    days = max(1, min(days, 90))
    since = time.strftime("%Y-%m-%d", time.gmtime(time.time() - (days - 1) * 86400))
    totals = {e: 0 for e in EVENTS}
    for r in _db().execute("SELECT event, SUM(n) AS n FROM metric_counts WHERE day >= ? GROUP BY event", (since,)):
        if r["event"] in totals:
            totals[r["event"]] = r["n"]
    return {
        "days": days,
        "since": since,
        "events": [{"event": e, "label": EVENTS[e], "count": _show(totals[e])} for e in EVENTS],
        "funnel": [{"event": e, "label": EVENTS[e], "count": _show(totals[e])} for e in FUNNEL],
        "regret_30d": REGRET,
        "stored": "Day, event name and a count. Nothing else.",
    }
