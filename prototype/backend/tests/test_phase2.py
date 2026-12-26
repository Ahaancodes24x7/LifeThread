"""Phase 2: AI story reading (mocked), voice transcription (mocked engine), Promise Stories + fact binding."""
import json
import re
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import ai, stt
from app.extract import verify_ai_cards
from app.main import app
from app.models import Anchor, Graph, Thread
from app.sample import RITIKA, RITIKA_STORY
from app.stories import PH, StoriesRequest, check_story, compose, inr

H = {"x-lifethread": "1"}


@pytest.fixture
def c():
    return TestClient(app, headers=H)


class FakeClient:
    """Stands in for anthropic.Anthropic(): returns one canned JSON text block, records the request."""

    def __init__(self, payload, stop_reason="end_turn"):
        self.payload, self.stop_reason, self.calls = payload, stop_reason, []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        text = self.payload if isinstance(self.payload, str) else json.dumps(self.payload)
        return SimpleNamespace(stop_reason=self.stop_reason, content=[SimpleNamespace(type="text", text=text)])


@pytest.fixture
def fake_ai():
    def use(payload, stop_reason="end_turn"):
        fc = FakeClient(payload, stop_reason)
        ai.set_client(fc)
        return fc
    yield use
    ai.set_client(None)


def card(**kw):
    base = dict(kind="support", label="Parents", who="Parents", amount=None, period="month", years=None,
                outstanding=None, co_borrower=None, source_span="", confidence=0.9)
    base.update(kw)
    return base


STORY = "Main mummy papa ko har mahine 15 hazaar bhejti hoon. Education loan 6 lakh baaki hai."


# ---------------------------------------------------------------- AI story reading

def test_ai_off_by_default_uses_rules(c, fake_ai):
    fc = fake_ai({"cards": []})
    r = c.post("/api/extract", json={"story": STORY}).json()
    assert r["extractor"] == "rules-v1" and fc.calls == []  # nothing sent unless the user opts in


def test_ai_reading_request_shape_and_result(c, fake_ai):
    fc = fake_ai({"cards": [
        card(amount=15000, source_span="mummy papa ko har mahine 15 hazaar bhejti hoon"),
        card(kind="liability", label="Education loan", who=None, period=None,
             outstanding=600000, source_span="Education loan 6 lakh baaki hai"),
    ]})
    r = c.post("/api/extract", json={"story": STORY, "use_ai": True}).json()
    assert r["extractor"].startswith("claude")
    assert [x["kind"] for x in r["cards"]] == ["support", "liability"]
    assert r["cards"][1]["outstanding"] == 600000
    kw = fc.calls[0]
    assert kw["model"] == "claude-opus-5-5"
    assert kw["output_config"]["format"]["type"] == "json_schema"
    assert kw["fallbacks"] == "default" and "server-side-fallback-2026-07-01" in kw["betas"]
    assert "thinking" not in kw and "budget_tokens" not in json.dumps(kw)


def test_ai_invented_amount_is_dropped_and_flagged():
    cards = verify_ai_cards([card(amount=25000, source_span="mummy papa ko har mahine 15 hazaar bhejti hoon")], STORY)
    assert cards[0].amount is None and "amount" in cards[0].missing


def test_ai_card_with_quote_not_in_story_is_dropped():
    assert verify_ai_cards([card(amount=15000, source_span="I send my parents 15k")], STORY) == []


def test_ai_card_confidence_capped_and_missing_recomputed():
    cards = verify_ai_cards([card(amount=15000, confidence=3, missing=["x"],
                                  source_span="har mahine 15 hazaar bhejti hoon")], STORY)
    assert cards[0].confidence <= 0.95 and cards[0].missing == ["years"]


@pytest.mark.parametrize("payload,stop", [("not json", "end_turn"), ({"cards": []}, "refusal"),
                                          ({"nope": 1}, "end_turn"), ({"cards": []}, "max_tokens")])
def test_ai_failure_falls_back_to_rules(c, fake_ai, payload, stop):
    fake_ai(payload, stop)
    r = c.post("/api/extract", json={"story": STORY, "use_ai": True}).json()
    assert r["extractor"] == "rules-v1" and r["fallback_reason"]
    assert any(x["kind"] == "support" for x in r["cards"])


def test_ai_unconfigured_falls_back_with_reason(c, monkeypatch):
    ai.set_client(None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("LIFETHREAD_LLM", raising=False)
    r = c.post("/api/extract", json={"story": STORY, "use_ai": True}).json()
    assert r["extractor"] == "rules-v1" and "isn't set up" in r["fallback_reason"]
    assert c.get("/api/capabilities").json()["llm"] is False


def test_ai_reading_is_rate_limited(c, fake_ai):
    fake_ai({"cards": []})
    for _ in range(10):
        assert c.post("/api/extract", json={"story": STORY, "use_ai": True}).status_code == 200
    assert c.post("/api/extract", json={"story": STORY, "use_ai": True}).status_code == 429
    assert c.post("/api/extract", json={"story": STORY}).status_code == 200  # the local reader is not limited


# ---------------------------------------------------------------- voice

def test_voice_transcribe_in_memory(c):
    seen = {}
    stt.set_override(lambda audio, lang: seen.update(n=len(audio), lang=lang) or
                     {"text": "har mahine 15 hazaar", "seconds": 3.0, "engine": "test"})
    try:
        r = c.post("/api/voice/transcribe", content=b"\x1aE\xdf\xa3fakewebm",
                   headers={**H, "content-type": "audio/webm"})
        assert r.status_code == 200 and r.json()["text"] == "har mahine 15 hazaar"
        assert seen == {"n": 12, "lang": "hinglish"}
    finally:
        stt.set_override(None)


def test_voice_rejects_non_audio_and_oversize(c):
    stt.set_override(lambda a, l: {"text": "", "seconds": 0, "engine": "test"})
    try:
        assert c.post("/api/voice/transcribe", content=b"x", headers={**H, "content-type": "text/plain"}).status_code == 415
        big = b"0" * (stt.MAX_BYTES + 1)
        assert c.post("/api/voice/transcribe", content=big, headers={**H, "content-type": "audio/webm"}).status_code == 413
    finally:
        stt.set_override(None)


def test_voice_needs_csrf_header():
    r = TestClient(app).post("/api/voice/transcribe", content=b"x", headers={"content-type": "audio/webm"})
    assert r.status_code == 403


def test_voice_never_written_to_db_or_disk(c, tmp_path):
    from app.db import conn
    stt.set_override(lambda a, l: {"text": "ok", "seconds": 1, "engine": "test"})
    try:
        c.post("/api/voice/transcribe", content=b"SECRETAUDIOBYTES", headers={**H, "content-type": "audio/webm"})
    finally:
        stt.set_override(None)
    db = conn()
    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        for row in db.execute(f"SELECT * FROM {name}").fetchall():
            assert b"SECRETAUDIO" not in repr(tuple(row)).encode()


def test_capabilities_and_mic_permission(c):
    r = c.get("/api/capabilities")
    assert set(r.json()) >= {"llm", "stt", "stt_engine"}
    assert "microphone=(self)" in r.headers["Permissions-Policy"]


# ---------------------------------------------------------------- stories

def test_inr_format():
    assert inr(15000) == "₹15,000" and inr(1910000) == "₹19.1 lakh" and inr(600000) == "₹6 lakh"
    assert inr(12500000) == "₹1.25 crore" and inr(1234567) == "₹12.3 lakh"


def test_ritika_stories_bind_every_number():
    out = compose(StoriesRequest(graph=RITIKA))
    assert out.stories and out.narrator == "templates-v1"
    for s in out.stories:
        assert [sc.kind for sc in s.scenes] == ["today", "cut", "replay", "close"]
        for sc in s.scenes:
            visible = PH.sub("", sc.text)
            assert not re.search(r"\d|₹", visible.replace(RITIKA.owner, "")), sc.text
            for fid in sc.facts:
                f = s.facts[fid]
                assert f.source in ("said", "entered", "engine") and f.note
                if f.source == "engine":
                    assert "engine" in f.note
        close = s.scenes[-1]
        assert not re.search(r"policy|premium|buy|sbi|plan for you|insurer", " ".join(close.steps), re.I)


def test_story_uses_users_own_words_when_they_match():
    g = Graph(owner="Ritika", threads=[Thread(id="p", kind="support", label="Parents' support", who="Mummy and Papa",
                                              amount=15000, period="month", years=12,
                                              source="Main mummy papa ko har mahine 15 hazaar bhejti hoon")])
    s = compose(StoriesRequest(graph=g)).stories[0]
    said = [f for f in s.facts.values() if f.source == "said"]
    assert said and said[0].quote.startswith("Main mummy") and said[0].display == "₹15,000"


def test_story_value_not_in_quote_is_marked_entered():
    g = Graph(owner="R", threads=[Thread(id="p", kind="support", label="Parents", amount=20000, period="month",
                                         years=5, source="har mahine 15 hazaar")])
    s = compose(StoriesRequest(graph=g)).stories[0]
    amt = s.facts[s.scenes[0].facts[0]]
    assert amt.source == "entered" and amt.quote is None


def test_job_switch_row_only_when_group_cover_ends():
    out = compose(StoriesRequest(graph=RITIKA))
    assert any(any("job switch" in r.label for r in s.scenes[1].rows) for s in out.stories)
    g = RITIKA.model_copy(deep=True)
    g.anchors = [a for a in g.anchors if a.kind != "group_cover"]
    out2 = compose(StoriesRequest(graph=g))
    assert not any(any("job switch" in r.label for r in s.scenes[1].rows) for s in out2.stories)


def test_check_story_rejects_stray_number():
    g = RITIKA
    s = compose(StoriesRequest(graph=g)).stories[0]
    t = next(t for t in g.threads if t.id == s.thread_id)
    s.scenes[0].text += " That is 3 times more than most."
    with pytest.raises(ValueError):
        check_story(s, g.owner, t)


def test_stories_endpoint_is_stateless(c):
    from app.db import conn
    before = {n: conn().execute(f"SELECT COUNT(*) FROM {n}").fetchone()[0]
              for (n,) in conn().execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
              if n != "rate_events"}
    r = c.post("/api/stories", json={"graph": RITIKA.model_dump()})
    assert r.status_code == 200 and r.json()["stories"]
    after = {n: conn().execute(f"SELECT COUNT(*) FROM {n}").fetchone()[0] for n in before}
    assert before == after


def test_ai_narration_validated(c, fake_ai):
    base = compose(StoriesRequest(graph=RITIKA))
    first = base.stories[0]
    today = first.scenes[0]
    good = "Warmly: " + today.text
    bad_id = first.scenes[2].id
    fc = fake_ai({"scenes": [{"id": today.id, "text": good},
                             {"id": bad_id, "text": "They would get 5 lakh more."}]})
    r = c.post("/api/stories", json={"graph": RITIKA.model_dump(), "narrate_ai": True}).json()
    s0 = next(s for s in r["stories"] if s["thread_id"] == first.thread_id)
    assert s0["scenes"][0]["text"] == good                      # passed the fact check
    assert s0["scenes"][2]["text"] == first.scenes[2].text      # stray number rejected -> template kept
    assert r["narrator"].startswith("claude")
    sent = fc.calls[0]["messages"][0]["content"]
    assert "₹" not in sent and "lakh" not in sent                # amounts never leave as numbers


def test_ai_narration_unavailable_keeps_templates(c, monkeypatch):
    ai.set_client(None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    r = c.post("/api/stories", json={"graph": RITIKA.model_dump(), "narrate_ai": True}).json()
    assert r["narrator"] == "templates-v1" and r["fallback_reason"]


def test_sample_story_still_parses_after_phase2(c):
    r = c.post("/api/extract", json={"story": RITIKA_STORY}).json()
    assert len(r["cards"]) >= 4
