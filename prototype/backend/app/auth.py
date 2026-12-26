"""Sign-in, sign-up, sessions and passkeys.

Flow (the same for "Log in" and "Sign up", so the API never reveals whether an account exists):
  1. POST /api/auth/otp/request  {contact}            → a code is sent to whatever contact was typed
  2. POST /api/auth/otp/verify   {contact, code}      → existing account: signed in
                                                        new contact: a 10-minute sign-up ticket
  3. POST /api/auth/signup       {ticket, name, consents} → account created with only name + verified contact
Alternatives: passkey (WebAuthn, discoverable credential) or an optional password the user set themselves.
"""
import json
import logging
import re
import uuid
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from webauthn import (generate_authentication_options, generate_registration_options, options_to_json,
                      verify_authentication_response, verify_registration_response)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                      ResidentKeyRequirement, UserVerificationRequirement)

from . import security as sec
from .config import settings
from .db import conn, now, tx
from .delivery import delivery, login_alert, otp_message
from .ratelimit import hit

router = APIRouter(prefix="/api/auth", tags=["auth"])
log = logging.getLogger("lifethread.auth")
COOKIE = "lt_session"
TERMS_VERSION = "2026-12-v1"
PRIVACY_VERSION = "2026-12-v1"
GENERIC_FAIL = "That code didn't work. Check it, or request a new one."


# ── request context ───────────────────────────────────────────────────────────
def client_ip(req: Request) -> str:
    if settings.trust_proxy:
        # Vercel sets x-vercel-forwarded-for itself; X-Forwarded-For's first hop is the visitor
        fwd = req.headers.get("x-vercel-forwarded-for") or req.headers.get("x-real-ip") or req.headers.get("x-forwarded-for")
        if fwd:
            return fwd.split(",")[0].strip()
    return req.client.host if req.client else "unknown"


def ip_prefix(ip: str) -> str:
    """Keep only the network part: enough to spot an unfamiliar sign-in, not enough to locate someone."""
    if ":" in ip:
        return ":".join(ip.split(":")[:3]) + "::/48"
    parts = ip.split(".")
    return ".".join(parts[:3]) + ".x" if len(parts) == 4 else "unknown"


def device_label(ua: str) -> str:
    ua = ua or ""
    browser = next((b for k, b in (("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"),
                                   ("Safari/", "Safari")) if k in ua), "Browser")
    os_ = next((o for k, o in (("Windows", "Windows"), ("Android", "Android"), ("iPhone", "iPhone"), ("iPad", "iPad"),
                               ("Mac OS", "macOS"), ("Linux", "Linux")) if k in ua), "unknown device")
    return f"{browser} on {os_}"


# ── sessions ──────────────────────────────────────────────────────────────────
class Session(BaseModel):
    hash: str
    user_id: str
    auth_at: int
    created_at: int


def start_session(resp: Response, req: Request, user_id: str, method: str, remember: bool, alert: bool = True) -> None:
    token = sec.new_token()
    t = now()
    abs_s = settings.session_remember_abs_s if remember else settings.session_abs_s
    device, ipp = device_label(req.headers.get("user-agent", "")), ip_prefix(client_ip(req))
    with tx() as c:
        c.execute("INSERT INTO sessions (hash, user_id, created_at, last_seen, expires_at, auth_at, method, device, ip_prefix, remember)"
                  " VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (sec.token_hash(token), user_id, t, t, t + abs_s, t, method, device, ipp, int(remember)))
        c.execute("INSERT INTO login_events (user_id, at, method, device, ip_prefix) VALUES (?,?,?,?,?)",
                  (user_id, t, method, device, ipp))
        contacts = c.execute("SELECT kind, value_enc FROM contacts WHERE user_id = ?", (user_id,)).fetchall()
    resp.set_cookie(COOKIE, token, max_age=abs_s if remember else None, httponly=True, secure=settings.cookie_secure,
                    samesite="strict", path="/api")
    if alert:
        for row in contacts:
            try:
                delivery.send("alert", sec.decrypt(row["value_enc"], b"contact"), login_alert(device, method))
            except Exception:
                log.warning("login alert could not be delivered")  # never block sign-in on an alert


def end_session(resp: Response, token_hash: Optional[str]) -> None:
    if token_hash:
        with tx() as c:
            c.execute("DELETE FROM sessions WHERE hash = ?", (token_hash,))
    resp.delete_cookie(COOKIE, path="/api", samesite="strict", secure=settings.cookie_secure, httponly=True)


def current_session(req: Request) -> Optional[Session]:
    token = req.cookies.get(COOKIE)
    if not token or len(token) > 100:
        return None
    h, t = sec.token_hash(token), now()
    row = conn().execute("SELECT * FROM sessions WHERE hash = ?", (h,)).fetchone()
    if not row:
        return None
    idle_out = not row["remember"] and t - row["last_seen"] > settings.session_idle_s
    if row["expires_at"] < t or idle_out:
        with tx() as c:
            c.execute("DELETE FROM sessions WHERE hash = ?", (h,))
        return None
    if t - row["last_seen"] > 30:
        with tx() as c:
            c.execute("UPDATE sessions SET last_seen = ? WHERE hash = ?", (t, h))
    return Session(hash=h, user_id=row["user_id"], auth_at=row["auth_at"], created_at=row["created_at"])


def require_session(req: Request) -> Session:
    s = current_session(req)
    if not s:
        raise HTTPException(401, "Please sign in.")
    return s


def require_recent_auth(s: Session = Depends(require_session)) -> Session:
    if now() - s.auth_at > settings.reauth_window_s:
        raise HTTPException(403, detail="reauth_required")
    return s


# ── OTP ───────────────────────────────────────────────────────────────────────
Purpose = Literal["auth", "recovery", "reauth", "add_contact"]


def issue_otp(req: Request, kind: str, value: str, purpose: str) -> dict:
    idx = sec.blind_index(value)
    hit(f"otp-ip:{client_ip(req)}", settings.otp_per_ip_per_hour, 3600)
    t = now()
    last = conn().execute("SELECT MAX(created_at) FROM otps WHERE contact_idx = ? AND purpose = ?", (idx, purpose)).fetchone()[0]
    if last and t - last < settings.otp_resend_cooldown_s:
        raise HTTPException(429, detail=f"Please wait {settings.otp_resend_cooldown_s - (t - last)}s before requesting another code.",
                            headers={"Retry-After": str(settings.otp_resend_cooldown_s - (t - last))})
    hit(f"otp-contact:{idx}", settings.otp_per_contact_per_hour, 3600)
    code = sec.new_otp()
    with tx() as c:
        c.execute("UPDATE otps SET used = 1 WHERE contact_idx = ? AND purpose = ? AND used = 0", (idx, purpose))
        c.execute("INSERT INTO otps (contact_idx, purpose, code_hash, created_at, expires_at) VALUES (?,?,?,?,?)",
                  (idx, purpose, sec.token_hash(f"{idx}:{purpose}:{code}"), t, t + settings.otp_ttl_s))
    try:
        delivery.send("otp", value, otp_message(code, purpose))
    except Exception:
        with tx() as c:  # never leave a code (or a cooldown) behind for a message that didn't go out
            c.execute("DELETE FROM otps WHERE contact_idx = ? AND created_at = ? AND purpose = ?", (idx, t, purpose))
        raise HTTPException(503, "We couldn't send a code right now. Please try again in a moment.") from None
    out = {"sent": True, "to": sec.mask(kind, value), "expires_in": settings.otp_ttl_s,
           "resend_in": settings.otp_resend_cooldown_s}
    if settings.dev:
        out["dev_code"] = code  # dev mode only — see config.py
    return out


def check_otp(value: str, purpose: str, code: str) -> None:
    idx = sec.blind_index(value)
    t = now()
    error: Optional[str] = None
    # decide and record inside the transaction, raise after it commits (raising inside would roll back
    # the attempt counter and make the attempt limit useless)
    with tx() as c:
        row = c.execute("SELECT * FROM otps WHERE contact_idx = ? AND purpose = ? AND used = 0 ORDER BY id DESC LIMIT 1",
                        (idx, purpose)).fetchone()
        if not row or row["expires_at"] < t or row["attempts"] >= settings.otp_max_attempts:
            error = GENERIC_FAIL
        elif not (re.fullmatch(r"\d{6}", code or "") and sec.same(row["code_hash"], sec.token_hash(f"{idx}:{purpose}:{code}"))):
            burned = row["attempts"] + 1 >= settings.otp_max_attempts
            c.execute("UPDATE otps SET attempts = attempts + 1, used = ? WHERE id = ?", (int(burned), row["id"]))
            error = "Too many wrong codes. Request a new one." if burned else GENERIC_FAIL
        else:
            c.execute("UPDATE otps SET used = 1 WHERE id = ?", (row["id"],))
    if error:
        raise HTTPException(400, error)


def user_for_contact(value: str) -> Optional[str]:
    row = conn().execute("SELECT user_id FROM contacts WHERE value_idx = ?", (sec.blind_index(value),)).fetchone()
    return row["user_id"] if row else None


def parse_contact(raw: str) -> tuple[str, str]:
    try:
        return sec.normalize_contact(raw)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None


class OtpRequest(BaseModel):
    contact: str = Field(min_length=3, max_length=254)
    purpose: Literal["auth", "recovery"] = "auth"


class OtpVerify(OtpRequest):
    code: str = Field(min_length=6, max_length=6)
    remember: bool = False


@router.post("/otp/request")
def otp_request(body: OtpRequest, req: Request) -> dict:
    kind, value = parse_contact(body.contact)
    # identical response whether or not an account exists
    return issue_otp(req, kind, value, body.purpose)


@router.post("/otp/verify")
def otp_verify(body: OtpVerify, req: Request, resp: Response) -> dict:
    kind, value = parse_contact(body.contact)
    hit(f"verify-ip:{client_ip(req)}", settings.login_per_ip_per_hour, 3600)
    check_otp(value, body.purpose, body.code)
    uid = user_for_contact(value)
    if uid:
        if body.purpose == "recovery":  # recovering: everything else is signed out
            with tx() as c:
                c.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
        start_session(resp, req, uid, "recovery code" if body.purpose == "recovery" else "one-time code", body.remember)
        return {"status": "signed_in", "recovered": body.purpose == "recovery"}
    ticket = sec.new_token()
    with tx() as c:
        c.execute("INSERT INTO tickets (hash, contact_kind, contact_enc, contact_idx, purpose, expires_at) VALUES (?,?,?,?,?,?)",
                  (sec.token_hash(ticket), kind, sec.encrypt(value, b"ticket"), sec.blind_index(value), "signup",
                   now() + settings.ticket_ttl_s))
    return {"status": "needs_profile", "ticket": ticket, "contact": sec.mask(kind, value)}


NAME_RE = re.compile(r"^[^\d<>{}\[\]@#$%^&*=+_~`|\\/:;\"]{1,60}$")


class Signup(BaseModel):
    ticket: str = Field(min_length=10, max_length=100)
    name: str = Field(min_length=1, max_length=60)
    accept_terms: bool
    accept_privacy: bool
    marketing: bool = False
    remember: bool = False

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not NAME_RE.match(v):
            raise ValueError("Use letters only for your name.")
        return v


CONSENT_DATA = {
    "terms": ["Agreement to the Terms"],
    "privacy_notice": ["Your name", "Your verified email or mobile"],
    "marketing": ["The email or mobile on your account"],
}


def record_consent(c, uid: str, purpose: str, version: str, granted: bool) -> None:
    c.execute("INSERT INTO consents (user_id, purpose, version, granted, at) VALUES (?,?,?,?,?)",
              (uid, purpose, version, int(granted), now()))
    from . import ledger  # local import: ledger imports this module
    prev = c.execute("SELECT action FROM consent_ledger WHERE user_id = ? AND purpose = ? AND action IN ('given','withdrawn') "
                     "ORDER BY seq DESC LIMIT 1", (uid, purpose)).fetchone()
    was = bool(prev and prev["action"] == "given")
    if granted != was:  # a "no" that was never a "yes" isn't a consent event
        ledger.append(c, uid, "given" if granted else "withdrawn", purpose, CONSENT_DATA[purpose], "LifeThread", version)


@router.post("/signup")
def signup(body: Signup, req: Request, resp: Response) -> dict:
    if not (body.accept_terms and body.accept_privacy):
        raise HTTPException(422, "Please read and accept the Terms and the Privacy Notice to create an account.")
    t = now()
    with tx() as c:
        row = c.execute("SELECT * FROM tickets WHERE hash = ? AND expires_at > ?", (sec.token_hash(body.ticket), t)).fetchone()
        if not row:
            raise HTTPException(400, "Your verification expired. Please verify your contact again.")
        c.execute("DELETE FROM tickets WHERE hash = ?", (row["hash"],))
        existing = c.execute("SELECT user_id FROM contacts WHERE value_idx = ?", (row["contact_idx"],)).fetchone()
        if existing:
            uid = existing["user_id"]
        else:
            uid = str(uuid.uuid4())
            value = sec.decrypt(row["contact_enc"], b"ticket")
            c.execute("INSERT INTO users (id, name_enc, created_at, updated_at) VALUES (?,?,?,?)",
                      (uid, sec.encrypt(body.name, b"name"), t, t))
            c.execute("INSERT INTO contacts (id, user_id, kind, value_enc, value_idx, verified_at, is_primary) VALUES (?,?,?,?,?,?,1)",
                      (str(uuid.uuid4()), uid, row["contact_kind"], sec.encrypt(value, b"contact"), row["contact_idx"], t))
            record_consent(c, uid, "terms", TERMS_VERSION, True)
            record_consent(c, uid, "privacy_notice", PRIVACY_VERSION, True)
            record_consent(c, uid, "marketing", PRIVACY_VERSION, body.marketing)
    start_session(resp, req, uid, "one-time code", body.remember, alert=bool(existing))
    return {"status": "signed_in", "created": not existing}


# ── password fallback ─────────────────────────────────────────────────────────
class PasswordLogin(BaseModel):
    contact: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)
    remember: bool = False


@router.post("/password/login")
def password_login(body: PasswordLogin, req: Request, resp: Response) -> dict:
    kind, value = parse_contact(body.contact)
    hit(f"pw-ip:{client_ip(req)}", settings.login_per_ip_per_hour, 3600)
    hit(f"pw-contact:{sec.blind_index(value)}", 8, 3600)
    uid = user_for_contact(value)
    stored = conn().execute("SELECT password_hash FROM users WHERE id = ?", (uid,)).fetchone()["password_hash"] if uid else None
    if not sec.check_password(stored, body.password):
        raise HTTPException(400, "That contact and password don't match. You can always sign in with a one-time code.")
    start_session(resp, req, uid, "password", body.remember)
    return {"status": "signed_in"}


# ── session endpoints ─────────────────────────────────────────────────────────
@router.get("/session")
def session_info(req: Request) -> dict:
    s = current_session(req)
    if not s:
        return {"signed_in": False, "dev": settings.dev}
    row = conn().execute("SELECT name_enc FROM users WHERE id = ?", (s.user_id,)).fetchone()
    return {"signed_in": True, "dev": settings.dev, "user_id": s.user_id, "name": sec.decrypt(row["name_enc"], b"name"),
            "recent_auth": now() - s.auth_at <= settings.reauth_window_s}


@router.post("/logout")
def logout(req: Request, resp: Response) -> dict:
    s = current_session(req)
    end_session(resp, s.hash if s else None)
    return {"ok": True}


@router.post("/reauth/request")
def reauth_request(req: Request, s: Session = Depends(require_session)) -> dict:
    row = conn().execute("SELECT kind, value_enc FROM contacts WHERE user_id = ? ORDER BY is_primary DESC LIMIT 1",
                         (s.user_id,)).fetchone()
    return issue_otp(req, row["kind"], sec.decrypt(row["value_enc"], b"contact"), "reauth")


class Code(BaseModel):
    code: str = Field(min_length=6, max_length=6)


@router.post("/reauth/verify")
def reauth_verify(body: Code, req: Request, s: Session = Depends(require_session)) -> dict:
    hit(f"verify-ip:{client_ip(req)}", settings.login_per_ip_per_hour, 3600)
    row = conn().execute("SELECT value_enc FROM contacts WHERE user_id = ? ORDER BY is_primary DESC LIMIT 1",
                         (s.user_id,)).fetchone()
    check_otp(sec.decrypt(row["value_enc"], b"contact"), "reauth", body.code)
    with tx() as c:
        c.execute("UPDATE sessions SET auth_at = ? WHERE hash = ?", (now(), s.hash))
    return {"ok": True}


# ── passkeys (WebAuthn) ───────────────────────────────────────────────────────
def _store_challenge(challenge: bytes, kind: str, user_id: Optional[str]) -> str:
    flow = sec.new_token(16)
    with tx() as c:
        c.execute("INSERT INTO webauthn_challenges (hash, challenge, user_id, kind, expires_at) VALUES (?,?,?,?,?)",
                  (sec.token_hash(flow), challenge, user_id, kind, now() + 300))
    return flow


def _take_challenge(flow: str, kind: str) -> tuple[bytes, Optional[str]]:
    with tx() as c:
        row = c.execute("SELECT * FROM webauthn_challenges WHERE hash = ? AND kind = ? AND expires_at > ?",
                        (sec.token_hash(flow), kind, now())).fetchone()
        if not row:
            raise HTTPException(400, "This passkey request expired. Please try again.")
        c.execute("DELETE FROM webauthn_challenges WHERE hash = ?", (row["hash"],))
    return row["challenge"], row["user_id"]


@router.post("/passkey/register/options")
def passkey_register_options(s: Session = Depends(require_session)) -> dict:
    name = sec.decrypt(conn().execute("SELECT name_enc FROM users WHERE id = ?", (s.user_id,)).fetchone()["name_enc"], b"name")
    existing = conn().execute("SELECT id FROM passkeys WHERE user_id = ?", (s.user_id,)).fetchall()
    opts = generate_registration_options(
        rp_id=settings.rp_id, rp_name=settings.rp_name, user_id=s.user_id.encode(), user_name=name, user_display_name=name,
        exclude_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(r["id"])) for r in existing],
        authenticator_selection=AuthenticatorSelectionCriteria(resident_key=ResidentKeyRequirement.REQUIRED,
                                                               user_verification=UserVerificationRequirement.REQUIRED),
    )
    return {"flow": _store_challenge(opts.challenge, "register", s.user_id), "options": json.loads(options_to_json(opts))}


class PasskeyVerify(BaseModel):
    flow: str = Field(min_length=10, max_length=60)
    credential: dict
    label: str = Field(default="Passkey", max_length=40)
    remember: bool = False


@router.post("/passkey/register/verify")
def passkey_register_verify(body: PasskeyVerify, s: Session = Depends(require_session)) -> dict:
    challenge, uid = _take_challenge(body.flow, "register")
    if uid != s.user_id:
        raise HTTPException(400, "This passkey request belongs to another session.")
    try:
        v = verify_registration_response(credential=body.credential, expected_challenge=challenge,
                                         expected_origin=sorted(settings.origins), expected_rp_id=settings.rp_id,
                                         require_user_verification=True)
    except Exception:
        raise HTTPException(400, "We couldn't verify that passkey.") from None
    with tx() as c:
        c.execute("INSERT INTO passkeys (id, user_id, public_key, sign_count, label, created_at) VALUES (?,?,?,?,?,?)",
                  (bytes_to_base64url(v.credential_id), s.user_id, v.credential_public_key, v.sign_count,
                   " ".join(body.label.split()) or "Passkey", now()))
    return {"ok": True}


@router.post("/passkey/login/options")
def passkey_login_options(req: Request) -> dict:
    hit(f"pk-ip:{client_ip(req)}", settings.login_per_ip_per_hour, 3600)
    opts = generate_authentication_options(rp_id=settings.rp_id, user_verification=UserVerificationRequirement.REQUIRED)
    return {"flow": _store_challenge(opts.challenge, "login", None), "options": json.loads(options_to_json(opts))}


@router.post("/passkey/login/verify")
def passkey_login_verify(body: PasskeyVerify, req: Request, resp: Response) -> dict:
    challenge, _ = _take_challenge(body.flow, "login")
    cred_id = str(body.credential.get("id", ""))[:512]
    row = conn().execute("SELECT * FROM passkeys WHERE id = ?", (cred_id,)).fetchone()
    if not row:
        raise HTTPException(400, "That passkey isn't registered with LifeThread.")
    try:
        v = verify_authentication_response(credential=body.credential, expected_challenge=challenge,
                                           expected_rp_id=settings.rp_id, expected_origin=sorted(settings.origins),
                                           credential_public_key=row["public_key"],
                                           credential_current_sign_count=row["sign_count"], require_user_verification=True)
    except Exception:
        raise HTTPException(400, "We couldn't verify that passkey.") from None
    with tx() as c:
        c.execute("UPDATE passkeys SET sign_count = ?, last_used = ? WHERE id = ?", (v.new_sign_count, now(), cred_id))
    start_session(resp, req, row["user_id"], "passkey", body.remember)
    return {"status": "signed_in"}
