"""Care Circle: talk about protection with friends without sharing amounts.

Deliberately separate from everything else:
- Its own database file (LIFETHREAD_CIRCLE_DB). Nothing here references the accounts database, and the
  Promise Graph never reaches the server at all.
- Members are stored under a pseudonym (HMAC of the account id with a circle-only key). Without the
  server key there is no way to join a member row back to an account.
- There is no field for money, cover, policies or purchases anywhere in this schema, so no purchase
  signal can reach a Circle. Pacts come from a fixed list, and none of them is about buying anything.
- No aggregates. The API never returns "3 of 5 done". A member's own progress is private unless they
  choose to share it, and nobody is ever shown as "not done".
"""
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from . import security as sec
from .auth import Session, client_ip, require_session
from .config import settings
from .ratelimit import hit

router = APIRouter(prefix="/api/circle", tags=["care-circle"])

_MEMBER_KEY = hmac.new(settings.data_key, b"lifethread/circle-member/v1", hashlib.sha256).digest()

MAX_MEMBERS = 8
MAX_CIRCLES = 5
INVITE_TTL_S = 7 * 86400
NUDGE_GAP_S = 7 * 86400  # one nudge per person per week, at most

PACTS: dict[str, dict] = {
    "map_promises": {"title": "We each map our promises this month",
                     "detail": "Write down who relies on you. Only you see your map.", "days": 30},
    "check_work_cover": {"title": "We each find out what our work cover is",
                         "detail": "Ask HR or check your offer letter, and whether it ends when you leave.", "days": 30},
    "family_talk": {"title": "We each have one conversation at home",
                    "detail": "Ask who relies on whom, and what would happen if plans changed.", "days": 30},
    "revisit_after_change": {"title": "We revisit our maps after a big change",
                             "detail": "A new job, a move, a loan or a wedding. Update your own map.", "days": 90},
}
PactKind = Literal["map_promises", "check_work_cover", "family_talk", "revisit_after_change"]

NUDGES: dict[str, str] = {
    "hello": "Thinking of you. No rush on anything.",
    "did_mine": "I did mine. Happy to sit with you on it, if you'd like.",
    "ask_me": "If you have questions about how I did it, just ask.",
}
NudgeKind = Literal["hello", "did_mine", "ask_me"]

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS circles (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  invite_hash TEXT UNIQUE,
  invite_expires INTEGER
);
CREATE TABLE IF NOT EXISTS members (
  circle_id TEXT NOT NULL REFERENCES circles(id) ON DELETE CASCADE,
  member_ref TEXT NOT NULL,
  display_name TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('owner','member')),
  joined_at INTEGER NOT NULL,
  PRIMARY KEY (circle_id, member_ref)
);
CREATE TABLE IF NOT EXISTS pacts (
  id TEXT PRIMARY KEY,
  circle_id TEXT NOT NULL REFERENCES circles(id) ON DELETE CASCADE,
  kind TEXT NOT NULL CHECK (kind IN ('map_promises','check_work_cover','family_talk','revisit_after_change')),
  created_by TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  ends_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS pact_marks (
  pact_id TEXT NOT NULL REFERENCES pacts(id) ON DELETE CASCADE,
  member_ref TEXT NOT NULL,
  shared INTEGER NOT NULL,
  at INTEGER NOT NULL,
  PRIMARY KEY (pact_id, member_ref)
);
CREATE TABLE IF NOT EXISTS nudges (
  id TEXT PRIMARY KEY,
  circle_id TEXT NOT NULL REFERENCES circles(id) ON DELETE CASCADE,
  from_ref TEXT NOT NULL,
  to_ref TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('hello','did_mine','ask_me')),
  at INTEGER NOT NULL,
  seen INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS prefs (
  member_ref TEXT PRIMARY KEY,
  nudges_off INTEGER NOT NULL DEFAULT 0
);
"""

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None


def _db_path() -> Path:
    return Path(os.environ.get("LIFETHREAD_CIRCLE_DB", settings.db_path.parent / "circle.db"))


def conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        p = _db_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(p, check_same_thread=False, isolation_level=None)
        _conn.row_factory = sqlite3.Row
        _conn.executescript(SCHEMA)
        _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA secure_delete=ON")
    return _conn


@contextmanager
def tx():
    with _lock:
        c = conn()
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise


def now() -> int:
    return int(time.time())


def member_ref(user_id: str) -> str:
    return hmac.new(_MEMBER_KEY, user_id.encode(), hashlib.sha256).hexdigest()


def _public_id(circle_id: str, ref: str) -> str:
    """A per-circle id for a member, so the same person can't be matched across circles by their id."""
    return hashlib.sha256(f"{circle_id}:{ref}".encode()).hexdigest()[:12]


TEXT_RE = re.compile(r"^[^<>{}\[\]@#$%^&*=+_~`|\\/;\"]{1,40}$")
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I


def _clean_text(v: str, what: str) -> str:
    v = " ".join(v.split())
    if not v or not TEXT_RE.match(v):
        raise ValueError(f"Please avoid symbols in the {what}.")
    return v


class CircleIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    display_name: str = Field(min_length=1, max_length=30)

    @field_validator("name")
    @classmethod
    def _n(cls, v: str) -> str:
        return _clean_text(v, "circle name")

    @field_validator("display_name")
    @classmethod
    def _d(cls, v: str) -> str:
        return _clean_text(v, "name others will see")


class JoinIn(BaseModel):
    code: str = Field(min_length=6, max_length=40)
    display_name: str = Field(min_length=1, max_length=30)

    @field_validator("display_name")
    @classmethod
    def _d(cls, v: str) -> str:
        return _clean_text(v, "name others will see")


class PactIn(BaseModel):
    kind: PactKind


class MarkIn(BaseModel):
    shared: bool = False  # private by default


class NudgeIn(BaseModel):
    to: str = Field(min_length=12, max_length=12)
    kind: NudgeKind


class PrefsIn(BaseModel):
    nudges_off: bool


def _membership(c, circle_id: str, ref: str) -> sqlite3.Row:
    m = c.execute("SELECT * FROM members WHERE circle_id = ? AND member_ref = ?", (circle_id, ref)).fetchone()
    if not m:
        raise HTTPException(404, "Circle not found.")
    return m


def _view(c, ref: str) -> dict:
    t = now()
    out = []
    for m in c.execute("SELECT c.*, m.role FROM circles c JOIN members m ON m.circle_id = c.id "
                       "WHERE m.member_ref = ? ORDER BY c.created_at", (ref,)):
        cid = m["id"]
        members = [{"id": _public_id(cid, r["member_ref"]), "name": r["display_name"], "role": r["role"],
                    "me": r["member_ref"] == ref, "joined_at": r["joined_at"]}
                   for r in c.execute("SELECT * FROM members WHERE circle_id = ? ORDER BY joined_at", (cid,))]
        pacts = []
        for p in c.execute("SELECT * FROM pacts WHERE circle_id = ? ORDER BY created_at DESC", (cid,)):
            marks = {r["member_ref"]: r for r in c.execute("SELECT * FROM pact_marks WHERE pact_id = ?", (p["id"],))}
            mine = marks.get(ref)
            # only names of people who chose to share; no count, no list of who hasn't
            shared_by = sorted(next((x["name"] for x in members if x["id"] == _public_id(cid, r)), "")
                               for r, row in marks.items() if row["shared"] and r != ref)
            pacts.append({"id": p["id"], "kind": p["kind"], **{k: PACTS[p["kind"]][k] for k in ("title", "detail")},
                          "ends_at": p["ends_at"], "active": p["ends_at"] > t,
                          "mine": None if not mine else {"done": True, "shared": bool(mine["shared"]), "at": mine["at"]},
                          "shared_by": [n for n in shared_by if n]})
        inbox = [{"id": n["id"], "from": next((x["name"] for x in members if x["id"] == _public_id(cid, n["from_ref"])), "Someone"),
                  "text": NUDGES[n["kind"]], "at": n["at"], "seen": bool(n["seen"])}
                 for n in c.execute("SELECT * FROM nudges WHERE circle_id = ? AND to_ref = ? ORDER BY at DESC LIMIT 20", (cid, ref))]
        out.append({"id": cid, "name": m["name"], "role": m["role"], "created_at": m["created_at"],
                    "invite_active": bool(m["invite_hash"] and (m["invite_expires"] or 0) > t),
                    "members": members, "pacts": pacts, "inbox": inbox})
    pref = c.execute("SELECT nudges_off FROM prefs WHERE member_ref = ?", (ref,)).fetchone()
    return {"circles": out, "nudges_off": bool(pref and pref["nudges_off"]),
            "pact_options": [{"kind": k, "title": v["title"], "detail": v["detail"], "days": v["days"]} for k, v in PACTS.items()],
            "nudge_options": [{"kind": k, "text": v} for k, v in NUDGES.items()],
            "limits": {"members": MAX_MEMBERS, "circles": MAX_CIRCLES}}


@router.get("")
def my_circles(s: Session = Depends(require_session)) -> dict:
    return _view(conn(), member_ref(s.user_id))


@router.post("")
def create(body: CircleIn, s: Session = Depends(require_session)) -> dict:
    ref = member_ref(s.user_id)
    with tx() as c:
        n = c.execute("SELECT COUNT(*) FROM members WHERE member_ref = ?", (ref,)).fetchone()[0]
        if n >= MAX_CIRCLES:
            raise HTTPException(422, f"You can be in up to {MAX_CIRCLES} circles.")
        cid = str(uuid.uuid4())
        c.execute("INSERT INTO circles (id, name, created_at) VALUES (?,?,?)", (cid, body.name, now()))
        c.execute("INSERT INTO members VALUES (?,?,?,?,?)", (cid, ref, body.display_name, "owner", now()))
    return {"ok": True, "id": cid}


@router.post("/{cid}/invite")
def invite(cid: str, s: Session = Depends(require_session)) -> dict:
    """A fresh invite code, valid for 7 days. Making a new one cancels the old one."""
    ref = member_ref(s.user_id)
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(12))
    code = f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"
    with tx() as c:
        _membership(c, cid, ref)
        c.execute("UPDATE circles SET invite_hash = ?, invite_expires = ? WHERE id = ?",
                  (sec.token_hash(raw), now() + INVITE_TTL_S, cid))
    return {"code": code, "expires_in": INVITE_TTL_S}


@router.delete("/{cid}/invite")
def cancel_invite(cid: str, s: Session = Depends(require_session)) -> dict:
    with tx() as c:
        _membership(c, cid, member_ref(s.user_id))
        c.execute("UPDATE circles SET invite_hash = NULL, invite_expires = NULL WHERE id = ?", (cid,))
    return {"ok": True}


@router.post("/join")
def join(body: JoinIn, req: Request, s: Session = Depends(require_session)) -> dict:
    hit(f"circle-join:{client_ip(req)}", 10, 3600)
    ref = member_ref(s.user_id)
    with tx() as c:
        row = c.execute("SELECT * FROM circles WHERE invite_hash = ? AND invite_expires > ?",
                        (sec.token_hash(re.sub(r"[^A-Z0-9]", "", body.code.upper())), now())).fetchone()
        if not row:
            raise HTTPException(404, "That invite code isn't valid or has expired. Ask for a new one.")
        if c.execute("SELECT 1 FROM members WHERE circle_id = ? AND member_ref = ?", (row["id"], ref)).fetchone():
            return {"ok": True, "id": row["id"], "already": True}
        if c.execute("SELECT COUNT(*) FROM members WHERE circle_id = ?", (row["id"],)).fetchone()[0] >= MAX_MEMBERS:
            raise HTTPException(422, f"This circle is full. Circles stay small: up to {MAX_MEMBERS} people.")
        if c.execute("SELECT COUNT(*) FROM members WHERE member_ref = ?", (ref,)).fetchone()[0] >= MAX_CIRCLES:
            raise HTTPException(422, f"You can be in up to {MAX_CIRCLES} circles.")
        c.execute("INSERT INTO members VALUES (?,?,?,?,?)", (row["id"], ref, body.display_name, "member", now()))
    return {"ok": True, "id": row["id"]}


def _leave(c, cid: str, ref: str) -> None:
    m = _membership(c, cid, ref)
    c.execute("DELETE FROM pact_marks WHERE member_ref = ? AND pact_id IN (SELECT id FROM pacts WHERE circle_id = ?)", (ref, cid))
    c.execute("DELETE FROM nudges WHERE circle_id = ? AND (from_ref = ? OR to_ref = ?)", (cid, ref, ref))
    c.execute("DELETE FROM members WHERE circle_id = ? AND member_ref = ?", (cid, ref))
    left = c.execute("SELECT member_ref FROM members WHERE circle_id = ? ORDER BY joined_at LIMIT 1", (cid,)).fetchone()
    if not left:
        c.execute("DELETE FROM circles WHERE id = ?", (cid,))
    elif m["role"] == "owner":
        c.execute("UPDATE members SET role = 'owner' WHERE circle_id = ? AND member_ref = ?", (cid, left["member_ref"]))


@router.post("/{cid}/leave")
def leave(cid: str, s: Session = Depends(require_session)) -> dict:
    with tx() as c:
        _leave(c, cid, member_ref(s.user_id))
    return {"ok": True}


@router.post("/{cid}/pacts")
def start_pact(cid: str, body: PactIn, s: Session = Depends(require_session)) -> dict:
    ref = member_ref(s.user_id)
    t = now()
    with tx() as c:
        _membership(c, cid, ref)
        if c.execute("SELECT 1 FROM pacts WHERE circle_id = ? AND kind = ? AND ends_at > ?", (cid, body.kind, t)).fetchone():
            raise HTTPException(409, "That pact is already running in this circle.")
        pid = str(uuid.uuid4())
        c.execute("INSERT INTO pacts VALUES (?,?,?,?,?,?)", (pid, cid, body.kind, ref, t, t + PACTS[body.kind]["days"] * 86400))
    return {"ok": True, "id": pid}


def _pact_for(c, pid: str, ref: str) -> sqlite3.Row:
    p = c.execute("SELECT * FROM pacts WHERE id = ?", (pid,)).fetchone()
    if not p:
        raise HTTPException(404, "Pact not found.")
    _membership(c, p["circle_id"], ref)
    return p


@router.put("/pacts/{pid}/mine")
def mark_done(pid: str, body: MarkIn, s: Session = Depends(require_session)) -> dict:
    """Mark your own part done. Others see it only if `shared` is true."""
    ref = member_ref(s.user_id)
    with tx() as c:
        _pact_for(c, pid, ref)
        c.execute("INSERT INTO pact_marks VALUES (?,?,?,?) ON CONFLICT(pact_id, member_ref) DO UPDATE SET shared = excluded.shared",
                  (pid, ref, int(body.shared), now()))
    return {"ok": True}


@router.delete("/pacts/{pid}/mine")
def unmark(pid: str, s: Session = Depends(require_session)) -> dict:
    ref = member_ref(s.user_id)
    with tx() as c:
        _pact_for(c, pid, ref)
        c.execute("DELETE FROM pact_marks WHERE pact_id = ? AND member_ref = ?", (pid, ref))
    return {"ok": True}


@router.post("/{cid}/nudges")
def nudge(cid: str, body: NudgeIn, s: Session = Depends(require_session)) -> dict:
    ref = member_ref(s.user_id)
    with tx() as c:
        _membership(c, cid, ref)
        to = next((r["member_ref"] for r in c.execute("SELECT member_ref FROM members WHERE circle_id = ?", (cid,))
                   if _public_id(cid, r["member_ref"]) == body.to), None)
        if not to or to == ref:
            raise HTTPException(404, "Member not found.")
        off = c.execute("SELECT nudges_off FROM prefs WHERE member_ref = ?", (to,)).fetchone()
        recent = c.execute("SELECT 1 FROM nudges WHERE circle_id = ? AND from_ref = ? AND to_ref = ? AND at > ?",
                           (cid, ref, to, now() - NUDGE_GAP_S)).fetchone()
        # same answer either way, so a sender can't tell that someone has turned nudges off
        if recent:
            raise HTTPException(429, "You've already sent them a note this week. Give it some time.")
        if not (off and off["nudges_off"]):
            c.execute("INSERT INTO nudges VALUES (?,?,?,?,?,?,0)", (str(uuid.uuid4()), cid, ref, to, body.kind, now()))
    return {"ok": True}


@router.post("/{cid}/inbox/seen")
def seen(cid: str, s: Session = Depends(require_session)) -> dict:
    ref = member_ref(s.user_id)
    with tx() as c:
        _membership(c, cid, ref)
        c.execute("UPDATE nudges SET seen = 1 WHERE circle_id = ? AND to_ref = ?", (cid, ref))
    return {"ok": True}


@router.put("/prefs")
def prefs(body: PrefsIn, s: Session = Depends(require_session)) -> dict:
    ref = member_ref(s.user_id)
    with tx() as c:
        c.execute("INSERT INTO prefs VALUES (?,?) ON CONFLICT(member_ref) DO UPDATE SET nudges_off = excluded.nudges_off",
                  (ref, int(body.nudges_off)))
        if body.nudges_off:
            c.execute("DELETE FROM nudges WHERE to_ref = ?", (ref,))
    return {"ok": True}


# ── used by the privacy centre ────────────────────────────────────────────────

def export_for(user_id: str) -> dict:
    v = _view(conn(), member_ref(user_id))
    return {"circles": [{k: c[k] for k in ("name", "role", "created_at", "members", "pacts", "inbox")} for c in v["circles"]],
            "nudges_off": v["nudges_off"]}


def erase_for(user_id: str) -> None:
    ref = member_ref(user_id)
    with tx() as c:
        for r in c.execute("SELECT circle_id FROM members WHERE member_ref = ?", (ref,)).fetchall():
            _leave(c, r["circle_id"], ref)
        c.execute("DELETE FROM prefs WHERE member_ref = ?", (ref,))
