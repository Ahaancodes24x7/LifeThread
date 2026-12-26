"""Consent ledger: one plain-language record per consent or disclosure, per account.

Designed around the DPDP Act 2023 and DPDP Rules 2025 idea of consent: each entry is for one purpose,
names the data and who receives it, records the notice version, and anything that can be withdrawn can
be withdrawn from the same screen, as easily as it was given. (Design intent for the prototype, not a
legal opinion: a pilot needs review by SBI Life's privacy and legal teams.)

Entries are append-only. Each row stores the hash of the previous row for the same account, so an edit
or deletion in the middle of someone's ledger is detectable (`verify`). Withdrawal appends a new row
rather than changing the old one.
"""
import hashlib
import json
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .auth import PRIVACY_VERSION, Session, require_session
from .db import conn, now, tx

router = APIRouter(prefix="/api/me/ledger", tags=["consent-ledger"])

# the table itself is created with the rest of the account schema in db.py

# purpose -> what it covers, in the words shown to the user
PURPOSES: dict[str, dict] = {
    "terms": {"title": "Terms of use", "withdrawable": False},
    "privacy_notice": {"title": "Privacy Notice", "withdrawable": False},
    "marketing": {"title": "Product news by email or SMS", "withdrawable": True},
    "ai_reading": {"title": "Reading my story with AI", "withdrawable": False},
    "ai_wording": {"title": "Polishing story wording with AI", "withdrawable": False},
    "anonymous_metrics": {"title": "Anonymous usage counts", "withdrawable": True},
    "share_pack": {"title": "A Share pack I made", "withdrawable": False},
}

GENESIS = "0" * 64


def _hash(prev: str, row: dict) -> str:
    body = json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256((prev + body).encode()).hexdigest()


def append(c, uid: str, action: str, purpose: str, data: list[str], recipient: str,
           notice_version: str = PRIVACY_VERSION) -> None:
    """Call inside an open transaction."""
    last = c.execute("SELECT row_hash FROM consent_ledger WHERE user_id = ? ORDER BY seq DESC LIMIT 1", (uid,)).fetchone()
    prev = last["row_hash"] if last else GENESIS
    row = {"user_id": uid, "action": action, "purpose": purpose, "data": data, "recipient": recipient,
           "notice_version": notice_version, "at": now()}
    c.execute("INSERT INTO consent_ledger (user_id, action, purpose, data, recipient, notice_version, at, prev_hash, row_hash) "
              "VALUES (?,?,?,?,?,?,?,?,?)",
              (uid, action, purpose, json.dumps(data, ensure_ascii=False), recipient, notice_version, row["at"], prev, _hash(prev, row)))


def entries(uid: str) -> list[dict]:
    return [{"seq": r["seq"], "action": r["action"], "purpose": r["purpose"],
             "title": PURPOSES.get(r["purpose"], {"title": r["purpose"]})["title"],
             "data": json.loads(r["data"]), "recipient": r["recipient"], "notice_version": r["notice_version"], "at": r["at"]}
            for r in conn().execute("SELECT * FROM consent_ledger WHERE user_id = ? ORDER BY seq", (uid,))]


def verify(uid: str) -> bool:
    prev = GENESIS
    for r in conn().execute("SELECT * FROM consent_ledger WHERE user_id = ? ORDER BY seq", (uid,)):
        row = {"user_id": uid, "action": r["action"], "purpose": r["purpose"], "data": json.loads(r["data"]),
               "recipient": r["recipient"], "notice_version": r["notice_version"], "at": r["at"]}
        if r["prev_hash"] != prev or r["row_hash"] != _hash(prev, row):
            return False
        prev = r["row_hash"]
    return True


def current(uid: str) -> dict[str, bool]:
    """Latest given/withdrawn state for each withdrawable purpose."""
    state: dict[str, bool] = {}
    for e in entries(uid):
        if e["action"] in ("given", "withdrawn"):
            state[e["purpose"]] = e["action"] == "given"
    return state


def record_if_signed_in(s: Optional[Session], purpose: str, data: list[str], recipient: str) -> None:
    if s:
        with tx() as c:
            append(c, s.user_id, "recorded", purpose, data, recipient)


@router.get("")
def view(s: Session = Depends(require_session)) -> dict:
    state = current(s.user_id)
    return {"entries": entries(s.user_id), "intact": verify(s.user_id),
            "active": {k: v for k, v in state.items() if PURPOSES.get(k, {}).get("withdrawable")},
            "purposes": PURPOSES}


class Change(BaseModel):
    purpose: Literal["anonymous_metrics"]
    granted: bool


@router.put("")
def change(body: Change, s: Session = Depends(require_session)) -> dict:
    with tx() as c:
        append(c, s.user_id, "given" if body.granted else "withdrawn", body.purpose,
               ["Counts of app steps used, per day. No account id, device id or IP address."], "LifeThread")
    return {"ok": True}


class ShareRecord(BaseModel):
    items: list[str] = Field(min_length=1, max_length=20)
    recipient: Literal["myself", "family", "sbi_life_advisor", "someone_else"]


RECIPIENTS = {"myself": "Me", "family": "Someone in my family", "sbi_life_advisor": "An SBI Life advisor",
              "someone_else": "Someone else I chose"}


@router.post("/share-pack")
def share_pack(body: ShareRecord, s: Session = Depends(require_session)) -> dict:
    """Records that you made a Share pack and what was in it. The pack itself is never sent to us."""
    items = [" ".join(i.split())[:80] for i in body.items if i.strip()]
    if not items:
        raise HTTPException(422, "Pick at least one thing to include.")
    with tx() as c:
        append(c, s.user_id, "recorded", "share_pack", items, RECIPIENTS[body.recipient])
    return {"ok": True}
