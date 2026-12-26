"""Privacy controls: view, export, correct and delete everything LifeThread holds about you.

Sensitive changes (removing a contact, setting a password, deleting the account) need a sign-in or
confirmation code from the last 5 minutes.
"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from . import circle, ledger
from . import security as sec
from .auth import (NAME_RE, PRIVACY_VERSION, Session, check_otp, client_ip, end_session, issue_otp,
                   parse_contact, record_consent, require_recent_auth, require_session)
from .config import settings
from .db import conn, now, tx
from .ratelimit import hit

router = APIRouter(prefix="/api/me", tags=["privacy"])


def _snapshot(uid: str, current_hash: Optional[str]) -> dict:
    c = conn()
    u = c.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    contacts = [{"id": r["id"], "kind": r["kind"], "value": sec.decrypt(r["value_enc"], b"contact"),
                 "verified_at": r["verified_at"], "primary": bool(r["is_primary"])}
                for r in c.execute("SELECT * FROM contacts WHERE user_id = ? ORDER BY is_primary DESC, verified_at", (uid,))]
    history = [{"purpose": r["purpose"], "version": r["version"], "granted": bool(r["granted"]), "at": r["at"]}
               for r in c.execute("SELECT * FROM consents WHERE user_id = ? ORDER BY id", (uid,))]
    current = {}
    for h in history:
        current[h["purpose"]] = h
    sessions = [{"id": r["hash"][:12], "device": r["device"], "network": r["ip_prefix"], "method": r["method"],
                 "signed_in_at": r["created_at"], "last_active": r["last_seen"], "current": r["hash"] == current_hash}
                for r in c.execute("SELECT * FROM sessions WHERE user_id = ? ORDER BY last_seen DESC", (uid,))]
    events = [{"at": r["at"], "method": r["method"], "device": r["device"], "network": r["ip_prefix"]}
              for r in c.execute("SELECT * FROM login_events WHERE user_id = ? ORDER BY at DESC LIMIT 50", (uid,))]
    passkeys = [{"id": r["id"][:16] + "…", "full_id": r["id"], "label": r["label"], "created_at": r["created_at"],
                 "last_used": r["last_used"]}
                for r in c.execute("SELECT * FROM passkeys WHERE user_id = ? ORDER BY created_at", (uid,))]
    return {
        "account": {"id": uid, "name": sec.decrypt(u["name_enc"], b"name"), "created_at": u["created_at"],
                    "updated_at": u["updated_at"], "password_set": bool(u["password_hash"])},
        "contacts": contacts,
        "consents": {"current": current, "history": history},
        "sessions": sessions,
        "sign_in_history": events,
        "passkeys": passkeys,
        "consent_ledger": {"entries": ledger.entries(uid), "intact": ledger.verify(uid)},
        "not_held_by_us": [
            "Your Promise Graph, stories and calculations: stored only in this browser in the prototype.",
            "Salary, income, health or financial details: never asked for at sign-up.",
            "Voice recordings of your story: turned into text in memory on our server, then discarded.",
            "Family voice notes: kept only in this browser on your device, never uploaded.",
            "Text you choose to have read by AI: sent to Anthropic for that one request; we keep no copy.",
            "Share packs: made in your browser. We keep only a record of what you chose to include, never the pack.",
            "Care Circle: kept in a separate database under a pseudonym, with no amounts, cover or purchases in it.",
        ],
        "retention": {
            "sign_in_history_days": 90,
            "one_time_codes": "deleted within an hour of expiry",
            "account": "until you delete it",
        },
    }


@router.get("")
def view(s: Session = Depends(require_session)) -> dict:
    return _snapshot(s.user_id, s.hash)


@router.get("/export")
def export(s: Session = Depends(require_session)) -> Response:
    data = _snapshot(s.user_id, s.hash)
    for p in data["passkeys"]:
        p.pop("full_id", None)
    data["care_circle"] = circle.export_for(s.user_id)
    data["exported_at"] = now()
    data["format"] = "lifethread-export/v1"
    return JSONResponse(data, headers={"Content-Disposition": 'attachment; filename="lifethread-my-data.json"'})


class Patch(BaseModel):
    name: str = Field(min_length=1, max_length=60)

    @field_validator("name")
    @classmethod
    def clean(cls, v: str) -> str:
        v = " ".join(v.split())
        if not NAME_RE.match(v):
            raise ValueError("Use letters only for your name.")
        return v


@router.patch("")
def correct(body: Patch, s: Session = Depends(require_session)) -> dict:
    with tx() as c:
        c.execute("UPDATE users SET name_enc = ?, updated_at = ? WHERE id = ?", (sec.encrypt(body.name, b"name"), now(), s.user_id))
    return {"ok": True}


class ContactIn(BaseModel):
    contact: str = Field(min_length=3, max_length=254)


class ContactVerify(ContactIn):
    code: str = Field(min_length=6, max_length=6)


@router.post("/contacts/request")
def add_contact_request(body: ContactIn, req: Request, s: Session = Depends(require_session)) -> dict:
    kind, value = parse_contact(body.contact)
    n = conn().execute("SELECT COUNT(*) FROM contacts WHERE user_id = ?", (s.user_id,)).fetchone()[0]
    if n >= 4:
        raise HTTPException(422, "You can keep up to 4 contacts.")
    return issue_otp(req, kind, value, "add_contact")


@router.post("/contacts/verify")
def add_contact_verify(body: ContactVerify, req: Request, s: Session = Depends(require_session)) -> dict:
    kind, value = parse_contact(body.contact)
    hit(f"verify-ip:{client_ip(req)}", settings.login_per_ip_per_hour, 3600)
    check_otp(value, "add_contact", body.code)
    idx = sec.blind_index(value)
    with tx() as c:
        owner = c.execute("SELECT user_id FROM contacts WHERE value_idx = ?", (idx,)).fetchone()
        if owner:
            # don't reveal whose it is
            raise HTTPException(409, "That contact can't be added." if owner["user_id"] != s.user_id else "Already on your account.")
        c.execute("INSERT INTO contacts (id, user_id, kind, value_enc, value_idx, verified_at, is_primary) VALUES (?,?,?,?,?,?,0)",
                  (str(uuid.uuid4()), s.user_id, kind, sec.encrypt(value, b"contact"), idx, now()))
    return {"ok": True}


@router.post("/contacts/{cid}/primary")
def make_primary(cid: str, s: Session = Depends(require_recent_auth)) -> dict:
    with tx() as c:
        if not c.execute("SELECT 1 FROM contacts WHERE id = ? AND user_id = ?", (cid, s.user_id)).fetchone():
            raise HTTPException(404, "Not found.")
        c.execute("UPDATE contacts SET is_primary = (id = ?) WHERE user_id = ?", (cid, s.user_id))
    return {"ok": True}


@router.delete("/contacts/{cid}")
def remove_contact(cid: str, s: Session = Depends(require_recent_auth)) -> dict:
    with tx() as c:
        rows = c.execute("SELECT id, is_primary FROM contacts WHERE user_id = ?", (s.user_id,)).fetchall()
        target = next((r for r in rows if r["id"] == cid), None)
        if not target:
            raise HTTPException(404, "Not found.")
        if len(rows) == 1:
            raise HTTPException(422, "This is your only way to sign in. Add another contact first, or delete your account.")
        c.execute("DELETE FROM contacts WHERE id = ?", (cid,))
        if target["is_primary"]:
            c.execute("UPDATE contacts SET is_primary = 1 WHERE id = (SELECT id FROM contacts WHERE user_id = ? LIMIT 1)", (s.user_id,))
    return {"ok": True}


class Marketing(BaseModel):
    granted: bool


@router.put("/consents/marketing")
def set_marketing(body: Marketing, s: Session = Depends(require_session)) -> dict:
    with tx() as c:
        record_consent(c, s.user_id, "marketing", PRIVACY_VERSION, body.granted)
    return {"ok": True}


class PasswordIn(BaseModel):
    password: str = Field(min_length=1, max_length=128)


@router.put("/password")
def set_password(body: PasswordIn, s: Session = Depends(require_recent_auth)) -> dict:
    problem = sec.password_problem(body.password)
    if problem:
        raise HTTPException(422, problem)
    with tx() as c:
        c.execute("UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?", (sec.hash_password(body.password), now(), s.user_id))
        c.execute("DELETE FROM sessions WHERE user_id = ? AND hash != ?", (s.user_id, s.hash))
    return {"ok": True}


@router.delete("/password")
def remove_password(s: Session = Depends(require_recent_auth)) -> dict:
    with tx() as c:
        c.execute("UPDATE users SET password_hash = NULL, updated_at = ? WHERE id = ?", (now(), s.user_id))
    return {"ok": True}


@router.delete("/passkeys/{pid}")
def remove_passkey(pid: str, s: Session = Depends(require_recent_auth)) -> dict:
    with tx() as c:
        n = c.execute("DELETE FROM passkeys WHERE id = ? AND user_id = ?", (pid, s.user_id)).rowcount
    if not n:
        raise HTTPException(404, "Not found.")
    return {"ok": True}


@router.delete("/sessions/{sid}")
def revoke_session(sid: str, s: Session = Depends(require_session)) -> dict:
    if len(sid) < 12:
        raise HTTPException(404, "Not found.")
    with tx() as c:
        c.execute("DELETE FROM sessions WHERE user_id = ? AND substr(hash, 1, 12) = ? AND hash != ?", (s.user_id, sid[:12], s.hash))
    return {"ok": True}


@router.post("/sessions/revoke-others")
def revoke_others(s: Session = Depends(require_session)) -> dict:
    with tx() as c:
        n = c.execute("DELETE FROM sessions WHERE user_id = ? AND hash != ?", (s.user_id, s.hash)).rowcount
    return {"ok": True, "signed_out": n}


class DeleteIn(BaseModel):
    confirm: str


@router.post("/delete")
def delete_account(body: DeleteIn, resp: Response, s: Session = Depends(require_recent_auth)) -> dict:
    """Erases the account now. Kept afterwards: a receipt id and timestamp, with no personal data."""
    if body.confirm != "DELETE":
        raise HTTPException(422, 'Type DELETE to confirm.')
    receipt = "del_" + uuid.uuid4().hex[:16]
    circle.erase_for(s.user_id)  # separate database: leave every circle first
    with tx() as c:
        c.execute("DELETE FROM users WHERE id = ?", (s.user_id,))  # cascades to contacts, consents, ledger, sessions, events, passkeys
        c.execute("DELETE FROM webauthn_challenges WHERE user_id = ?", (s.user_id,))
        c.execute("INSERT INTO deletion_receipts (id, deleted_at) VALUES (?, ?)", (receipt, now()))
    end_session(resp, None)
    return {"ok": True, "receipt": receipt}

