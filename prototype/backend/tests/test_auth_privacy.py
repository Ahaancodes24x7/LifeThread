import itertools
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import security as sec
from app.config import settings
from app.db import conn, tx
from app.delivery import delivery
from app.main import app

H = {"x-lifethread": "1"}
_n = itertools.count(1)


def new_client() -> TestClient:
    return TestClient(app, headers=H)


def fresh_email() -> str:
    return f"user{next(_n)}@example.com"


def cool() -> None:
    """Skip past the resend cooldown (tests run faster than a human)."""
    with tx() as db:
        db.execute("UPDATE otps SET created_at = created_at - 120")


def reauth(c: TestClient) -> None:
    cool()
    code = c.post("/api/auth/reauth/request").json()["dev_code"]
    assert c.post("/api/auth/reauth/verify", json={"code": code}).status_code == 200


def request_code(c: TestClient, contact: str, purpose: str = "auth") -> str:
    cool()
    r = c.post("/api/auth/otp/request", json={"contact": contact, "purpose": purpose})
    assert r.status_code == 200, r.text
    return r.json()["dev_code"]


def signup(c: TestClient, contact: str | None = None, name: str = "Ritika Sharma", marketing: bool = False) -> str:
    contact = contact or fresh_email()
    code = request_code(c, contact)
    v = c.post("/api/auth/otp/verify", json={"contact": contact, "code": code}).json()
    assert v["status"] == "needs_profile"
    r = c.post("/api/auth/signup", json={"ticket": v["ticket"], "name": name, "accept_terms": True,
                                          "accept_privacy": True, "marketing": marketing})
    assert r.status_code == 200, r.text
    return contact


def expire_auth_window(c: TestClient) -> None:
    with tx() as db:
        db.execute("UPDATE sessions SET auth_at = auth_at - 10000")


# ── 1. passwordless login ─────────────────────────────────────────────────────
def test_signup_then_login_with_otp():
    c = new_client()
    contact = signup(c)
    assert c.get("/api/auth/session").json()["signed_in"]
    c.post("/api/auth/logout")
    assert not c.get("/api/auth/session").json()["signed_in"]
    code = request_code(c, contact)
    r = c.post("/api/auth/otp/verify", json={"contact": contact, "code": code})
    assert r.json()["status"] == "signed_in"


def test_phone_numbers_normalise():
    assert sec.normalize_contact("98765 43210") == ("phone", "+919876543210")
    assert sec.normalize_contact("+91-98765-43210") == ("phone", "+919876543210")
    assert sec.normalize_contact("09876543210") == ("phone", "+919876543210")
    with pytest.raises(ValueError):
        sec.normalize_contact("12345")
    c = new_client()
    signup(c, "9876500001")
    assert new_client().post("/api/auth/otp/request", json={"contact": "abc"}).status_code == 422


def test_password_fallback_is_optional_and_needs_recent_auth():
    c = new_client()
    contact = signup(c)
    expire_auth_window(c)
    assert c.put("/api/me/password", json={"password": "correct horse battery"}).json()["detail"] == "reauth_required"
    code = c.post("/api/auth/reauth/request").json()["dev_code"]
    assert c.post("/api/auth/reauth/verify", json={"code": code}).status_code == 200
    assert c.put("/api/me/password", json={"password": "short"}).status_code == 422
    assert c.put("/api/me/password", json={"password": "correct horse battery"}).status_code == 200
    other = new_client()
    assert other.post("/api/auth/password/login", json={"contact": contact, "password": "wrong password!"}).status_code == 400
    assert other.post("/api/auth/password/login", json={"contact": contact, "password": "correct horse battery"}).json()["status"] == "signed_in"
    row = conn().execute("SELECT password_hash FROM users").fetchall()
    assert all(r[0] is None or r[0].startswith("$argon2id$") for r in row)


def test_passkey_options_are_discoverable_and_single_use():
    c = new_client()
    signup(c)
    r = c.post("/api/auth/passkey/register/options").json()
    assert r["options"]["authenticatorSelection"]["residentKey"] == "required"
    assert r["options"]["rp"]["id"] == settings.rp_id
    lo = new_client().post("/api/auth/passkey/login/options").json()
    bad = new_client().post("/api/auth/passkey/login/verify", json={"flow": lo["flow"], "credential": {"id": "nope"}})
    assert bad.status_code == 400
    again = new_client().post("/api/auth/passkey/login/verify", json={"flow": lo["flow"], "credential": {"id": "nope"}})
    assert "expired" in again.json()["detail"]  # challenge consumed on first use


# ── 2. minimal registration ───────────────────────────────────────────────────
def test_signup_accepts_only_name_and_contact():
    c = new_client()
    contact = fresh_email()
    v = c.post("/api/auth/otp/verify", json={"contact": contact, "code": request_code(c, contact)}).json()
    r = c.post("/api/auth/signup", json={"ticket": v["ticket"], "name": "Aarav", "accept_terms": True, "accept_privacy": True,
                                          "salary": 900000, "health": "diabetic"})
    assert r.status_code == 200
    cols = {row[1] for row in conn().execute("PRAGMA table_info(users)")}
    assert cols == {"id", "name_enc", "password_hash", "created_at", "updated_at"}
    dump = "\n".join(str(tuple(r)) for t in ("users", "contacts", "consents") for r in conn().execute(f"SELECT * FROM {t}"))
    assert "900000" not in dump and "diabetic" not in dump


def test_name_rejects_markup():
    c = new_client()
    contact = fresh_email()
    v = c.post("/api/auth/otp/verify", json={"contact": contact, "code": request_code(c, contact)}).json()
    r = c.post("/api/auth/signup", json={"ticket": v["ticket"], "name": "<script>", "accept_terms": True, "accept_privacy": True})
    assert r.status_code == 422


# ── 3. explicit consent ───────────────────────────────────────────────────────
def test_signup_requires_terms_and_privacy_separately_and_marketing_defaults_off():
    c = new_client()
    contact = fresh_email()
    v = c.post("/api/auth/otp/verify", json={"contact": contact, "code": request_code(c, contact)}).json()
    for terms, privacy in ((False, True), (True, False)):
        r = c.post("/api/auth/signup", json={"ticket": v["ticket"], "name": "A", "accept_terms": terms, "accept_privacy": privacy})
        assert r.status_code == 422
    r = c.post("/api/auth/signup", json={"ticket": v["ticket"], "name": "A", "accept_terms": True, "accept_privacy": True})
    assert r.status_code == 200
    cur = c.get("/api/me").json()["consents"]["current"]
    assert cur["terms"]["granted"] and cur["privacy_notice"]["granted"]
    assert cur["marketing"]["granted"] is False


def test_marketing_consent_can_be_withdrawn_and_is_logged():
    c = new_client()
    signup(c, marketing=True)
    c.put("/api/me/consents/marketing", json={"granted": False})
    me = c.get("/api/me").json()["consents"]
    assert me["current"]["marketing"]["granted"] is False
    assert [h["granted"] for h in me["history"] if h["purpose"] == "marketing"] == [True, False]


# ── 4. account protection ─────────────────────────────────────────────────────
def test_otp_expires():
    c = new_client()
    contact = fresh_email()
    code = request_code(c, contact)
    with tx() as db:
        db.execute("UPDATE otps SET expires_at = 0")
    assert c.post("/api/auth/otp/verify", json={"contact": contact, "code": code}).status_code == 400


def test_otp_burns_after_max_attempts():
    c = new_client()
    contact = fresh_email()
    code = request_code(c, contact)
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(settings.otp_max_attempts):
        c.post("/api/auth/otp/verify", json={"contact": contact, "code": wrong})
    assert c.post("/api/auth/otp/verify", json={"contact": contact, "code": code}).status_code == 400


def test_otp_single_use_and_resend_cooldown():
    c = new_client()
    contact = fresh_email()
    r = c.post("/api/auth/otp/request", json={"contact": contact})
    code = r.json()["dev_code"]
    assert c.post("/api/auth/otp/request", json={"contact": contact}).status_code == 429  # cooldown
    assert c.post("/api/auth/otp/verify", json={"contact": contact, "code": code}).status_code == 200
    assert c.post("/api/auth/otp/verify", json={"contact": contact, "code": code}).status_code == 400


def test_rate_limit_per_ip():
    c = new_client()
    codes = [c.post("/api/auth/otp/request", json={"contact": fresh_email()}).status_code for _ in range(settings.otp_per_ip_per_hour + 1)]
    assert codes[-1] == 429 and all(x == 200 for x in codes[:-1])


def test_no_account_enumeration_on_request():
    c = new_client()
    known = signup(c)
    cool()
    a = new_client().post("/api/auth/otp/request", json={"contact": known}).json()
    b = new_client().post("/api/auth/otp/request", json={"contact": fresh_email()}).json()
    assert set(a) == set(b) and a["sent"] and b["sent"]


def test_codes_and_tokens_never_stored_in_plain():
    c = new_client()
    contact = signup(c)
    code = request_code(c, contact)
    rows = conn().execute("SELECT code_hash FROM otps").fetchall()
    assert all(code not in r[0] for r in rows)
    c.post("/api/auth/otp/verify", json={"contact": contact, "code": code})
    token = None  # cookie is scoped to path=/api, so read it from the jar
    for ck in c.cookies.jar:
        if ck.name == "lt_session":
            token = ck.value
    assert token and not conn().execute("SELECT 1 FROM sessions WHERE hash = ?", (token,)).fetchone()


def test_session_cookie_flags():
    c = new_client()
    contact = fresh_email()
    v = c.post("/api/auth/otp/verify", json={"contact": contact, "code": request_code(c, contact)}).json()
    r = c.post("/api/auth/signup", json={"ticket": v["ticket"], "name": "A", "accept_terms": True, "accept_privacy": True})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api" in cookie
    assert "max-age" not in cookie  # not remembered → browser-session cookie


def test_idle_session_expires():
    c = new_client()
    signup(c)
    with tx() as db:
        db.execute("UPDATE sessions SET last_seen = last_seen - ?", (settings.session_idle_s + 5,))
    assert not c.get("/api/auth/session").json()["signed_in"]


def test_login_alert_sent_to_contacts():
    c = new_client()
    contact = signup(c)
    delivery.outbox.clear()
    c2 = new_client()
    c2.post("/api/auth/otp/verify", json={"contact": contact, "code": request_code(c2, contact)})
    alerts = [m for m in delivery.outbox if m[0] == "alert"]
    assert alerts and alerts[0][1] == contact and "New sign-in" in alerts[0][2]


def test_recovery_signs_out_everywhere_else():
    a, b = new_client(), new_client()
    contact = signup(a)
    b.post("/api/auth/otp/verify", json={"contact": contact, "code": request_code(b, contact, "recovery"), "purpose": "recovery"})
    assert b.get("/api/auth/session").json()["signed_in"]
    assert not a.get("/api/auth/session").json()["signed_in"]


def test_csrf_guard():
    bare = TestClient(app)
    assert bare.post("/api/auth/otp/request", json={"contact": fresh_email()}).status_code == 403
    evil = TestClient(app, headers={**H, "origin": "https://evil.example"})
    assert evil.post("/api/auth/otp/request", json={"contact": fresh_email()}).status_code == 403


def test_security_headers():
    r = new_client().get("/api/health")
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"


# ── 5. privacy controls ───────────────────────────────────────────────────────
def test_view_export_correct():
    c = new_client()
    contact = signup(c, name="Ritika")
    me = c.get("/api/me").json()
    assert me["account"]["name"] == "Ritika" and me["contacts"][0]["value"] == contact
    assert c.patch("/api/me", json={"name": "Ritika S"}).status_code == 200
    ex = c.get("/api/me/export")
    assert "attachment" in ex.headers["content-disposition"]
    assert ex.json()["account"]["name"] == "Ritika S" and ex.json()["format"] == "lifethread-export/v1"


def test_add_and_remove_contact():
    c = new_client()
    signup(c)
    phone = "9876500099"
    cool()
    code = c.post("/api/me/contacts/request", json={"contact": phone}).json()["dev_code"]
    assert c.post("/api/me/contacts/verify", json={"contact": phone, "code": code}).status_code == 200
    contacts = c.get("/api/me").json()["contacts"]
    assert len(contacts) == 2
    expire_auth_window(c)
    assert c.delete(f"/api/me/contacts/{contacts[1]['id']}").status_code == 403
    reauth(c)
    assert c.delete(f"/api/me/contacts/{contacts[1]['id']}").status_code == 200
    assert c.delete(f"/api/me/contacts/{contacts[0]['id']}").status_code == 422  # last one


def test_revoke_other_sessions():
    a, b = new_client(), new_client()
    contact = signup(a)
    b.post("/api/auth/otp/verify", json={"contact": contact, "code": request_code(b, contact)})
    assert a.post("/api/me/sessions/revoke-others").json()["signed_out"] == 1
    assert not b.get("/api/auth/session").json()["signed_in"] and a.get("/api/auth/session").json()["signed_in"]


def test_delete_account_erases_everything():
    c = new_client()
    contact = signup(c)
    uid = c.get("/api/auth/session").json()["user_id"]
    expire_auth_window(c)
    assert c.post("/api/me/delete", json={"confirm": "DELETE"}).status_code == 403
    reauth(c)
    assert c.post("/api/me/delete", json={"confirm": "nope"}).status_code == 422
    r = c.post("/api/me/delete", json={"confirm": "DELETE"})
    assert r.status_code == 200 and r.json()["receipt"].startswith("del_")
    for table in ("users", "contacts", "consents", "sessions", "login_events", "passkeys"):
        col = "id" if table == "users" else "user_id"
        assert not conn().execute(f"SELECT 1 FROM {table} WHERE {col} = ?", (uid,)).fetchone(), table
    assert sec.blind_index(contact) not in str([tuple(r) for r in conn().execute("SELECT * FROM contacts")])
    assert not c.get("/api/auth/session").json()["signed_in"]


# ── 6. claims we make are true ────────────────────────────────────────────────
def test_contact_and_name_encrypted_at_rest():
    c = new_client()
    contact = signup(c, name="Manya Bhatia")
    raw = sqlite3.connect(settings.db_path)
    blob = "\n".join(str(r) for t in ("users", "contacts", "tickets") for r in raw.execute(f"SELECT * FROM {t}"))
    raw.close()
    assert contact not in blob and "Manya" not in blob
    assert "v1:" in blob  # AES-GCM envelope present


def test_encryption_roundtrip_and_tamper_detection():
    t = sec.encrypt("hello", b"contact")
    assert sec.decrypt(t, b"contact") == "hello"
    with pytest.raises(Exception):
        sec.decrypt(t, b"name")  # wrong associated data
    assert sec.encrypt("hello") != sec.encrypt("hello")  # random nonce


def test_failed_delivery_leaves_no_code_or_cooldown(monkeypatch):
    c = new_client()
    contact = fresh_email()

    def boom(*a, **k):
        raise RuntimeError("gateway down")

    monkeypatch.setattr(delivery, "send", boom)
    assert c.post("/api/auth/otp/request", json={"contact": contact}).status_code == 503
    assert not conn().execute("SELECT 1 FROM otps WHERE contact_idx = ?", (sec.blind_index(contact),)).fetchone()
    monkeypatch.undo()
    assert c.post("/api/auth/otp/request", json={"contact": contact}).status_code == 200
