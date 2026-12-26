"""Phase 3: Care Circle (separate, pseudonymous, no money), Protection Bridge, consent ledger, metrics."""
import itertools
import re
import sqlite3

from fastapi.testclient import TestClient

from app import circle, ledger
from app.bridge import MatchIn, match
from app.db import tx
from app.main import app
from app.models import Anchor, Graph, Thread
from app.sample import RITIKA
from app.config import settings
from test_auth_privacy import H, reauth, signup

_n = itertools.count(1)


def user(name="Ritika Sharma", marketing=False) -> TestClient:
    c = TestClient(app, headers=H)
    signup(c, f"p3user{next(_n)}@example.com", name=name, marketing=marketing)
    return c


def make_circle(owner: TestClient, name="College friends") -> str:
    r = owner.post("/api/circle", json={"name": name, "display_name": "Ritika"})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def invite_and_join(owner, cid, guest, display="Aman") -> None:
    code = owner.post(f"/api/circle/{cid}/invite").json()["code"]
    r = guest.post("/api/circle/join", json={"code": code, "display_name": display})
    assert r.status_code == 200, r.text


# ── Care Circle ───────────────────────────────────────────────────────────────

def test_circle_lives_in_its_own_database_with_no_account_ids():
    a = user()
    cid = make_circle(a)
    acct_db = sqlite3.connect(settings.db_path)
    tables = {r[0] for r in acct_db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert not tables & {"circles", "members", "pacts", "nudges"}, "circle tables must not be in the accounts DB"
    uid = a.get("/api/auth/session").json()["user_id"]
    dump = "\n".join(circle.conn().iterdump())
    assert uid not in dump  # members are pseudonymous
    assert circle.member_ref(uid) in dump
    assert cid in dump


def test_circle_schema_has_nowhere_to_put_money_or_purchases():
    cols = " ".join(r[1] for t in ("circles", "members", "pacts", "pact_marks", "nudges", "prefs")
                    for r in circle.conn().execute(f"PRAGMA table_info({t})"))
    for word in ("amount", "cover", "policy", "premium", "sum", "purchase", "bought", "gap", "income"):
        assert word not in cols


def test_pacts_are_a_fixed_list_and_none_is_about_buying():
    a = user()
    cid = make_circle(a)
    for kind in ("buy_policy", "buy_term_plan", "purchase"):
        assert a.post(f"/api/circle/{cid}/pacts", json={"kind": kind}).status_code == 422
    text = " ".join(p["title"] + " " + p["detail"] for p in circle.PACTS.values()).lower()
    for word in ("buy", "purchase", "policy", "premium", "insurance"):
        assert word not in text
    assert a.post(f"/api/circle/{cid}/pacts", json={"kind": "map_promises"}).status_code == 200
    assert a.post(f"/api/circle/{cid}/pacts", json={"kind": "map_promises"}).status_code == 409


def test_invite_join_and_limits():
    a, b = user(), user("Aman Verma")
    cid = make_circle(a)
    invite_and_join(a, cid, b)
    v = b.get("/api/circle").json()["circles"][0]
    assert [m["name"] for m in v["members"]] == ["Ritika", "Aman"]
    assert sum(m["me"] for m in v["members"]) == 1
    # codes are single-circle, hashed, and a new code cancels the old one
    old = a.post(f"/api/circle/{cid}/invite").json()["code"]
    new = a.post(f"/api/circle/{cid}/invite").json()["code"]
    assert old != new and re.fullmatch(r"[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}", new)
    assert old.replace("-", "") not in "\n".join(circle.conn().iterdump())
    c3 = user("Neha")
    assert c3.post("/api/circle/join", json={"code": old, "display_name": "Neha"}).status_code == 404
    assert c3.post("/api/circle/join", json={"code": new.lower(), "display_name": "Neha"}).status_code == 200
    # outsiders can't see or act on a circle
    out = user("Outsider")
    assert out.post(f"/api/circle/{cid}/pacts", json={"kind": "family_talk"}).status_code == 404
    assert out.get("/api/circle").json()["circles"] == []


def test_no_aggregates_and_progress_is_private_unless_shared():
    a, b = user(), user("Aman Verma")
    cid = make_circle(a)
    invite_and_join(a, cid, b)
    pid = a.post(f"/api/circle/{cid}/pacts", json={"kind": "map_promises"}).json()["id"]
    assert b.put(f"/api/circle/pacts/{pid}/mine", json={}).status_code == 200  # done, not shared
    pa = a.get("/api/circle").json()["circles"][0]["pacts"][0]
    assert pa["shared_by"] == [] and pa["mine"] is None
    for k in ("done", "count", "total", "percent", "remaining", "not_done"):
        assert k not in pa
    b.put(f"/api/circle/pacts/{pid}/mine", json={"shared": True})
    assert a.get("/api/circle").json()["circles"][0]["pacts"][0]["shared_by"] == ["Aman"]
    b.delete(f"/api/circle/pacts/{pid}/mine")
    assert a.get("/api/circle").json()["circles"][0]["pacts"][0]["shared_by"] == []


def test_nudges_are_preset_weekly_and_can_be_turned_off_silently():
    a, b = user(), user("Aman Verma")
    cid = make_circle(a)
    invite_and_join(a, cid, b)
    to_b = next(m["id"] for m in a.get("/api/circle").json()["circles"][0]["members"] if not m["me"])
    assert a.post(f"/api/circle/{cid}/nudges", json={"to": to_b, "kind": "custom text"}).status_code == 422
    assert a.post(f"/api/circle/{cid}/nudges", json={"to": to_b, "kind": "hello"}).status_code == 200
    inbox = b.get("/api/circle").json()["circles"][0]["inbox"]
    assert inbox[0]["from"] == "Ritika" and inbox[0]["text"] == circle.NUDGES["hello"]
    assert a.post(f"/api/circle/{cid}/nudges", json={"to": to_b, "kind": "hello"}).status_code == 429
    # turning nudges off clears the inbox, and a sender gets the same answer as before
    b.put("/api/circle/prefs", json={"nudges_off": True})
    assert b.get("/api/circle").json()["circles"][0]["inbox"] == []
    to_a = next(m["id"] for m in b.get("/api/circle").json()["circles"][0]["members"] if not m["me"])
    a.put("/api/circle/prefs", json={"nudges_off": True})
    assert b.post(f"/api/circle/{cid}/nudges", json={"to": to_a, "kind": "ask_me"}).status_code == 200
    assert a.get("/api/circle").json()["circles"][0]["inbox"] == []


def test_member_ids_differ_between_circles():
    a, b = user(), user("Aman Verma")
    c1, c2 = make_circle(a, "One"), make_circle(a, "Two")
    invite_and_join(a, c1, b)
    invite_and_join(a, c2, b)
    ids = [next(m["id"] for m in c["members"] if m["name"] == "Aman") for c in a.get("/api/circle").json()["circles"]]
    assert ids[0] != ids[1]


def test_leaving_passes_ownership_and_last_one_out_deletes():
    a, b = user(), user("Aman Verma")
    cid = make_circle(a)
    invite_and_join(a, cid, b)
    a.post(f"/api/circle/{cid}/leave")
    assert b.get("/api/circle").json()["circles"][0]["role"] == "owner"
    b.post(f"/api/circle/{cid}/leave")
    assert circle.conn().execute("SELECT 1 FROM circles WHERE id = ?", (cid,)).fetchone() is None


def test_account_deletion_and_export_cover_the_circle():
    a, b = user(), user("Aman Verma")
    cid = make_circle(a)
    invite_and_join(a, cid, b)
    exp = b.get("/api/me/export").json()
    assert exp["care_circle"]["circles"][0]["name"] == "College friends"
    reauth(b)
    assert b.post("/api/me/delete", json={"confirm": "DELETE"}).status_code == 200
    names = [m["name"] for m in a.get("/api/circle").json()["circles"][0]["members"]]
    assert names == ["Ritika"]


def test_circle_needs_sign_in_and_csrf_header():
    anon = TestClient(app, headers=H)
    assert anon.get("/api/circle").status_code == 401
    a = user()
    bare = TestClient(app, cookies=a.cookies)
    assert bare.post("/api/circle", json={"name": "X", "display_name": "Y"}).status_code == 403


# ── Protection Bridge ─────────────────────────────────────────────────────────

def test_bridge_uses_engine_numbers_and_never_quotes():
    out = match(MatchIn(graph=RITIKA))
    assert out.status == "gap" and out.facts.gap > 0
    assert out.facts.term_years == 15 and out.facts.longest_promise
    text = " ".join(out.look_for + [o.why for o in out.options] + [o.plain for o in out.options]).lower()
    for word in ("premium of", "per month for", "recommend", "best plan", "you should buy", "eligible"):
        assert word not in text
    assert "does not recommend" in out.disclaimer
    assert out.feed_source == "illustrative"
    assert {o.id for o in out.options} == {"level_term", "reducing_cover", "increasing_cover", "premium_back"}
    assert next(o for o in out.options if o.id == "premium_back").relates == "neutral"


def test_bridge_flags_job_bound_cover_and_co_applicant_loan():
    out = match(MatchIn(graph=RITIKA))
    joined = " ".join(out.look_for)
    assert "change jobs" in joined
    assert out.facts.gap_after_job_switch and out.facts.gap_after_job_switch > out.facts.gap
    assert "co-applicant" not in joined  # her loan is already held by its own loan cover
    g = Graph(owner="A", threads=[Thread(id="l", kind="liability", label="Education loan", outstanding=600000, co_borrower="Papa")])
    assert "co-applicant" in " ".join(match(MatchIn(graph=g)).look_for)


def test_bridge_held_and_empty_graphs():
    held = Graph(owner="A", threads=[Thread(id="t", kind="final", label="Final expenses", amount=100000)],
                 anchors=[Anchor(id="a", kind="savings", label="Savings", amount=500000)])
    out = match(MatchIn(graph=held))
    assert out.status == "held" and "nothing you need" in out.look_for[0].lower()
    assert all(o.relates != "relates" for o in out.options)
    assert match(MatchIn(graph=Graph())).status == "empty"


def test_bridge_loan_heavy_gap_relates_to_reducing_cover():
    g = Graph(owner="A", threads=[Thread(id="l", kind="liability", label="Home loan", outstanding=3_000_000)])
    out = match(MatchIn(graph=g))
    assert next(o for o in out.options if o.id == "reducing_cover").relates == "relates"
    assert out.facts.loan_share == 1.0


def test_bridge_handoff_link_carries_no_personal_data():
    c = TestClient(app, headers=H)
    r = c.post("/api/bridge/match", json={"graph": RITIKA.model_dump()})
    assert r.status_code == 200
    url = r.json()["handoff_url"]
    assert url.startswith("https://www.sbilife.co.in/")
    assert set(re.findall(r"[?&]([^=]+)=", url)) == {"utm_source", "utm_medium"}
    assert "Ritika" not in url and "Nothing from LifeThread is sent" in r.json()["handoff_note"]


# ── Consent ledger ────────────────────────────────────────────────────────────

def test_signup_writes_a_chained_ledger_and_no_for_marketing_is_not_an_entry():
    a = user()
    v = a.get("/api/me/ledger").json()
    assert [e["purpose"] for e in v["entries"]] == ["terms", "privacy_notice"]
    assert v["intact"] is True
    a.put("/api/me/consents/marketing", json={"granted": True})
    a.put("/api/me/consents/marketing", json={"granted": False})
    v = a.get("/api/me/ledger").json()
    assert [(e["purpose"], e["action"]) for e in v["entries"]][-2:] == [("marketing", "given"), ("marketing", "withdrawn")]
    assert v["active"]["marketing"] is False


def test_ledger_detects_tampering():
    a = user()
    uid = a.get("/api/auth/session").json()["user_id"]
    assert ledger.verify(uid)
    with tx() as c:
        c.execute("UPDATE consent_ledger SET recipient = 'Someone else' WHERE user_id = ? AND purpose = 'terms'", (uid,))
    assert ledger.verify(uid) is False
    assert a.get("/api/me/ledger").json()["intact"] is False


def test_share_pack_and_metrics_consent_are_recorded():
    a = user()
    assert a.post("/api/me/ledger/share-pack", json={"items": ["Monthly support for Mummy and Papa"], "recipient": "family"}).status_code == 200
    assert a.post("/api/me/ledger/share-pack", json={"items": ["x"], "recipient": "an insurer's CRM"}).status_code == 422
    a.put("/api/me/ledger", json={"purpose": "anonymous_metrics", "granted": True})
    v = a.get("/api/me/ledger").json()
    sp = next(e for e in v["entries"] if e["purpose"] == "share_pack")
    assert sp["recipient"] == "Someone in my family" and sp["action"] == "recorded"
    assert v["active"]["anonymous_metrics"] is True
    assert a.put("/api/me/ledger", json={"purpose": "terms", "granted": False}).status_code == 422


def test_ai_use_is_recorded_for_signed_in_users(monkeypatch):
    from app import ai
    monkeypatch.setattr(ai, "available", lambda: False)
    a = user()
    a.post("/api/extract", json={"story": "I send 10000 a month to my parents", "use_ai": True})
    # AI not configured: nothing was sent, so nothing to record
    assert all(e["purpose"] != "ai_reading" for e in a.get("/api/me/ledger").json()["entries"])
    monkeypatch.setattr(ai, "available", lambda: True)
    monkeypatch.setattr(ai, "read_story", lambda s: (_ for _ in ()).throw(ai.AIUnavailable("down.")))
    a.post("/api/extract", json={"story": "I send 10000 a month to my parents", "use_ai": True})
    e = next(e for e in a.get("/api/me/ledger").json()["entries"] if e["purpose"] == "ai_reading")
    assert "Anthropic" in e["recipient"]


# ── Metrics ───────────────────────────────────────────────────────────────────

def test_metrics_store_only_day_event_count_and_hide_small_numbers():
    c = TestClient(app, headers=H)
    assert c.post("/api/metrics/event", json={"event": "not_an_event"}).status_code == 422
    for _ in range(3):
        assert c.post("/api/metrics/event", json={"event": "handoff_opened"}).status_code == 204
    for _ in range(6):
        c.post("/api/metrics/event", json={"event": "bridge_viewed"})
    s = c.get("/api/metrics/summary").json()
    counts = {e["event"]: e["count"] for e in s["events"]}
    assert counts["handoff_opened"] == "fewer than 5"
    assert isinstance(counts["bridge_viewed"], int) and counts["bridge_viewed"] >= 6
    assert s["regret_30d"]["status"] == "not available in the prototype"
    from app.db import conn
    cols = [r[1] for r in conn().execute("PRAGMA table_info(metric_counts)")]
    assert cols == ["day", "event", "n"]
