from fastapi.testclient import TestClient

from app.extract import extract, parse_amount
from app.main import app
from app.sample import RITIKA_STORY

client = TestClient(app, headers={"x-lifethread": "1"})


def test_parse_amounts():
    assert parse_amount("12 hazaar") == 12000
    assert parse_amount("1.2 lakh") == 120000
    assert parse_amount("₹6,00,000") == 600000
    assert parse_amount("15k") == 15000
    assert parse_amount("2 crore") == 2e7
    assert parse_amount("second year mein 3 saal") is None


def test_ritika_story_extracts_expected_cards():
    cards = extract(RITIKA_STORY)
    kinds = [c.kind for c in cards]
    assert kinds.count("support") == 1 and kinds.count("commitment") == 1
    assert "liability" in kinds and "group_cover" in kinds and "savings" in kinds
    sup = next(c for c in cards if c.kind == "support")
    assert sup.amount == 12000 and sup.period == "month" and sup.years == 15
    fee = next(c for c in cards if c.kind == "commitment")
    assert fee.amount == 120000 and fee.years == 3      # engineering, second year → 3 left
    loan = next(c for c in cards if c.kind == "liability")
    assert loan.outstanding == 600000 and loan.co_borrower == "Papa"
    assert next(c for c in cards if c.kind == "group_cover").amount == 1e6
    assert next(c for c in cards if c.kind == "savings").amount == 150000


def test_never_invents_amounts():
    cards = extract("I send money home every month")
    assert cards and cards[0].amount is None and "amount" in cards[0].missing


def test_every_card_has_source_span_in_story():
    for c in extract(RITIKA_STORY):
        assert c.source_span
        for part in c.source_span.split(" … "):
            assert part.strip() in RITIKA_STORY


def test_english_story():
    cards = extract("I send 15k per month to my parents for 10 years. My home loan is 40 lakh.")
    assert any(c.kind == "support" and c.amount == 15000 and c.years == 10 for c in cards)
    assert any(c.kind == "liability" and c.outstanding == 4e6 for c in cards)


def test_api_round_trip():
    assert client.get("/api/health").json()["ok"]
    s = client.get("/api/sample").json()
    r = client.post("/api/mirror", json={"graph": s["graph"]}).json()
    assert r["engine_version"] == "1.0.0" and 18.9e5 < r["gap"] < 19.3e5
    e = client.post("/api/extract", json={"story": s["story"]}).json()
    assert e["extractor"] == "rules-v1" and len(e["cards"]) >= 5


def test_api_validation():
    bad = {"graph": {"threads": [{"id": "x", "kind": "support", "label": "x", "amount": -5}]}}
    assert client.post("/api/mirror", json=bad).status_code == 422
    assert client.post("/api/extract", json={"story": ""}).status_code == 422
