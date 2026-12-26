"""Phase 1 story extractor: rule-based, English + Hinglish.

It turns a typed story into PROPOSED cards. Nothing is stored until the user confirms each one.
Rules: never invent an amount the user did not say (missing values are listed in `missing`),
and keep the exact words each card came from (`source_span`).

Phase 2 replaces `extract()` with an LLM call that returns the same `ProposedCard` shape, so the
frontend and the confirm-each-card flow do not change.
"""
import re
from typing import Literal, Optional

from pydantic import BaseModel

CardKind = Literal["support", "commitment", "liability", "final", "dream",
                   "group_cover", "personal_cover", "savings", "credit_life"]


class ProposedCard(BaseModel):
    kind: CardKind
    label: str
    who: Optional[str] = None
    amount: Optional[float] = None
    period: Optional[Literal["month", "year"]] = None
    years: Optional[float] = None
    outstanding: Optional[float] = None
    co_borrower: Optional[str] = None
    source_span: str
    confidence: float
    missing: list[str] = []


UNITS = {
    "k": 1e3, "thousand": 1e3, "hazaar": 1e3, "hazar": 1e3, "hajar": 1e3, "hazaar.": 1e3,
    "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "l": 1e5,
    "crore": 1e7, "crores": 1e7, "cr": 1e7,
}
AMOUNT = re.compile(r"(?:₹|rs\.?|inr)?\s*(\d+(?:[.,]\d+)*)\s*(k|thousand|hazaar|hazar|hajar|lakhs?|lacs?|crores?|cr|l)?\b", re.I)
ORDINAL = {"first": 1, "1st": 1, "pehla": 1, "second": 2, "2nd": 2, "doosra": 2, "dusra": 2,
           "third": 3, "3rd": 3, "teesra": 3, "fourth": 4, "4th": 4, "final": 4, "last": 4}
COURSE_YEARS = {"engineering": 4, "btech": 4, "b.tech": 4, "mbbs": 5, "law": 5, "mba": 2, "college": 3, "degree": 3}
PEOPLE = {
    "papa": "Papa", "father": "Father", "dad": "Dad", "pitaji": "Papa",
    "mummy": "Mummy", "mumma": "Mummy", "maa": "Ma", "ma": "Ma", "mother": "Mother", "mom": "Mom",
    "bhai": "Brother", "brother": "Brother", "behen": "Sister", "sister": "Sister", "didi": "Sister",
    "dadi": "Grandmother", "nani": "Grandmother", "dada": "Grandfather", "nana": "Grandfather",
}

SPLIT = re.compile(r"(?<!\d)\.|\.(?!\d)|[;\n]|,(?!\d)|\baur\b|\band\b|\bplus\b", re.I)


def amounts_in(text: str) -> list[float]:
    """Every money amount written in `text` (bare numbers under 1000 are years/ages, not money)."""
    found: list[float] = []
    for m in AMOUNT.finditer(text):
        raw, unit = m.group(1).replace(",", ""), (m.group(2) or "").lower()
        try:
            value = float(raw)
        except ValueError:
            continue
        if unit:
            value *= UNITS[unit]
        elif value < 1000:
            continue
        found.append(value)
    return found


def parse_amount(text: str) -> Optional[float]:
    best: Optional[float] = None
    for m in AMOUNT.finditer(text):
        raw, unit = m.group(1).replace(",", ""), (m.group(2) or "").lower()
        try:
            value = float(raw)
        except ValueError:
            continue
        if unit:
            value *= UNITS[unit]
        elif value < 1000:  # a bare small number is a year, age or count, not money
            continue
        best = value if best is None else max(best, value)
    return best


def _has(text: str, *words: str) -> bool:
    return any(re.search(rf"\b{re.escape(w)}\b", text, re.I) for w in words)


def _person(text: str) -> Optional[str]:
    for word, name in PEOPLE.items():
        if _has(text, word):
            return name
    return None


def _years_left(text: str) -> Optional[float]:
    m = re.search(r"(\d+)\s*(?:saal|years?|yrs?)\s*(?:aur|more|left|baaki|remaining)?", text, re.I)
    if m and _has(text, "left", "baaki", "remaining", "more", "aur", "for", "tak"):
        return float(m.group(1))
    course = next((n for c, n in COURSE_YEARS.items() if _has(text, c)), None)
    year_no = next((n for w, n in ORDINAL.items() if re.search(rf"\b{w}\s+(?:year|saal)", text, re.I)), None)
    if course and year_no:
        return float(max(course - year_no + 1, 1))
    return None


def _card_for(seg: str) -> Optional[ProposedCard]:
    s = seg.strip()
    if len(s) < 4:
        return None
    amount = parse_amount(s)
    who = _person(s)
    monthly = _has(s, "month", "monthly", "mahine", "mahina", "har mahine", "per month", "pm")

    if _has(s, "credit life", "loan cover", "loan insurance", "rinn raksha"):
        return ProposedCard(kind="credit_life", label="Credit-life cover on loan", amount=amount, source_span=s,
                            confidence=0.7, missing=[] if amount else ["amount"])
    if _has(s, "company", "employer", "office", "group") and _has(s, "cover", "insurance", "term", "policy"):
        return ProposedCard(kind="group_cover", label="Employer group cover", amount=amount, source_span=s,
                            confidence=0.8 if amount else 0.55, missing=[] if amount else ["amount"])
    if _has(s, "term plan", "life cover", "life insurance", "policy", "lic") and not _has(s, "company", "employer"):
        return ProposedCard(kind="personal_cover", label="My life cover", amount=amount, source_span=s,
                            confidence=0.65, missing=[] if amount else ["amount"])
    if _has(s, "savings", "saving", "bachat", "fd", "saved", "bank mein"):
        return ProposedCard(kind="savings", label="Savings I'd count", amount=amount, source_span=s,
                            confidence=0.7, missing=[] if amount else ["amount"])
    if _has(s, "loan", "emi", "karza", "karz", "udhaar"):
        co = None
        if _has(s, "co-applicant", "co applicant", "coapplicant", "co-borrower", "co borrower", "guarantor", "co-signed", "cosigned", "jointly"):
            co = who or "Co-borrower"
        kind_word = "Education" if _has(s, "education", "study", "padhai", "college") else ("Home" if _has(s, "home", "ghar ka", "house") else "")
        return ProposedCard(kind="liability", label=f"{kind_word} loan".strip().capitalize(), outstanding=amount,
                            co_borrower=co, source_span=s, confidence=0.9 if amount else 0.6,
                            missing=[] if amount else ["outstanding"])
    if _has(s, "fees", "fee", "tuition", "padhai", "school", "college", "engineering", "btech", "mbbs", "coaching"):
        years = _years_left(s)
        target = who or "Sibling"
        missing = [f for f, v in (("amount", amount), ("years", years)) if v is None]
        return ProposedCard(kind="commitment", label=f"{target}’s education", who=target, amount=amount,
                            period="month" if monthly else "year", years=years, source_span=s,
                            confidence=0.75 if not missing else 0.6, missing=missing)
    if _has(s, "send", "bhejta", "bhejti", "bhejte", "dete", "deta", "deti", "support", "ghar", "home", "parents", "kharcha"):
        target = who if who in ("Ma", "Mummy", "Mother", "Mom", "Papa", "Father", "Dad") else "Parents"
        if _has(s, "ghar", "home", "parents"):
            target = "Ma & Papa" if who in (None, "Ma", "Papa") else target
        years = _years_left(s)
        missing = [f for f, v in (("amount", amount), ("years", years)) if v is None]
        return ProposedCard(kind="support", label=f"Support for {target}", who=target, amount=amount,
                            period="month" if monthly or amount is None or amount < 100000 else "year",
                            years=years, source_span=s, confidence=0.85 if amount else 0.6, missing=missing)
    if _has(s, "dream", "sapna", "want to buy", "plan to", "trip", "car", "startup", "own house", "apna ghar"):
        return ProposedCard(kind="dream", label=s[:60], amount=amount, source_span=s, confidence=0.5)
    return None


def _merge_fragments(cards: list[ProposedCard]) -> list[ProposedCard]:
    """'bhai ka second year hai aur fees 1.2 lakh hai' splits into two half-cards: join them."""
    out: list[ProposedCard] = []
    for c in cards:
        prev = out[-1] if out else None
        if prev and prev.kind == c.kind and c.kind in ("commitment", "support") and (prev.missing or c.missing):
            for f in ("amount", "years", "who"):
                if getattr(prev, f) is None and getattr(c, f) is not None:
                    setattr(prev, f, getattr(c, f))
            if c.amount is not None:
                prev.period = c.period
            if prev.who and c.kind == "commitment":
                prev.label = f"{prev.who}’s education"
            prev.source_span = f"{prev.source_span} … {c.source_span.strip()}"
            prev.missing = [f for f in prev.missing if getattr(prev, f) is None]
            prev.confidence = max(prev.confidence, c.confidence)
            continue
        out.append(c)
    return out


def extract(story: str) -> list[ProposedCard]:
    story = story[:4000]
    cards: list[ProposedCard] = []
    for seg in SPLIT.split(story):
        if not seg:
            continue
        card = _card_for(seg)
        if card:
            cards.append(card)
    cards = _merge_fragments(cards)
    # a co-signed loan often says who in a neighbouring clause ("... jisme papa co-applicant hain")
    for i, c in enumerate(cards):
        if c.kind == "liability" and c.co_borrower in (None, "Co-borrower"):
            joined = story[story.find(c.source_span):][:160]
            if _has(joined, "co-applicant", "co applicant", "co-borrower", "guarantor", "co-signed"):
                cards[i].co_borrower = _person(joined) or "Co-borrower"
    return cards


def verify_ai_cards(raw_cards: list[dict], story: str) -> list[ProposedCard]:
    """The AI proposes; this code decides. A card survives only if its quote is really in the story,
    and any amount on it is one the user actually wrote in that quote. Anything else is cleared and
    flagged as missing, so the user fills it in."""
    norm_story = " ".join(story.split()).lower()
    out: list[ProposedCard] = []
    for raw in raw_cards[:20]:
        try:
            card = ProposedCard.model_validate({**raw, "missing": []})
        except Exception:
            continue
        span = " ".join(card.source_span.split())
        if not span or span.lower() not in norm_story:
            continue
        card.source_span = span
        said = amounts_in(span)
        for field in ("amount", "outstanding"):
            v = getattr(card, field)
            if v is not None and not any(abs(v - s) < 0.5 for s in said):
                setattr(card, field, None)
        value_field = "outstanding" if card.kind == "liability" else "amount"
        missing = []
        if card.kind != "dream" and getattr(card, value_field) is None:
            missing.append(value_field)
        if card.kind in ("support", "commitment") and not card.years:
            missing.append("years")
        card.missing = missing
        card.confidence = max(0.0, min(card.confidence, 0.95))
        out.append(card)
    return out
