"""Protection Bridge: from "what's not held" to an informed conversation with SBI Life.

Stateless, like the Mirror: the graph comes in with the request and nothing is stored.
What it does:
- turns the Continuity Mirror result into a short "what to look for" list (amount range, term,
  whether cover survives a job change), every figure coming from the engine or the user's own entries;
- explains common kinds of term cover in plain words, from a feed file, and says which of them
  relate to this graph and why;
- gives a plain link to SBI Life. Nothing from LifeThread is sent with it.
What it never does: quote a premium, name a "best" plan, judge suitability or eligibility. Those stay
with SBI Life, which is regulated to do them.
"""
import json
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter
from pydantic import BaseModel

from .engine import ENGINE_VERSION, compute
from .models import Assumptions, Graph, MirrorRequest, Scenario
from .stories import _years, inr

router = APIRouter(prefix="/api/bridge", tags=["protection-bridge"])

FEED = json.loads((Path(__file__).with_name("term_options.json")).read_text(encoding="utf-8"))
HANDOFF_URL = FEED["insurer_url"] + "?utm_source=lifethread&utm_medium=protection_bridge"
DISCLAIMER = ("LifeThread does not recommend a plan, quote a premium or check eligibility. "
              "SBI Life does that, with you, before you buy anything.")


class MatchIn(BaseModel):
    graph: Graph
    assumptions: Assumptions = Assumptions()


class Option(BaseModel):
    id: str
    name: str
    plain: str
    good_to_know: list[str]
    ask: list[str]
    relates: Literal["relates", "maybe", "neutral"]
    why: str


class Facts(BaseModel):
    gap: float
    gap_low: float
    gap_high: float
    term_years: Optional[float]
    longest_promise: Optional[str]
    gap_after_job_switch: Optional[float]
    loan_share: float


class MatchOut(BaseModel):
    engine_version: str
    feed_version: str
    feed_source: str
    feed_note: str
    status: Literal["held", "gap", "empty"]
    facts: Facts
    look_for: list[str]
    options: list[Option]
    riders_note: str
    handoff_url: str
    handoff_note: str
    disclaimer: str


def match(body: MatchIn) -> MatchOut:
    g, a = body.graph, body.assumptions
    today = compute(MirrorRequest(graph=g, assumptions=a))
    job_bound = [x for x in g.anchors if x.kind == "group_cover" and x.ends_on_job_change and x.amount > 0]
    switch = compute(MirrorRequest(graph=g, assumptions=a, scenario=Scenario(job_switch=True))) if job_bound else None

    by_id = {t.id: t for t in g.threads}
    open_threads = [r for r in today.threads if r.gap > 0.5]
    # if nothing is open today, the job-switch view decides what to look for
    basis = open_threads or ([r for r in switch.threads if r.gap > 0.5] if switch else [])
    timed = [by_id[r.id] for r in basis if by_id[r.id].kind in ("support", "commitment") and by_id[r.id].years > 0]
    longest = max(timed, key=lambda t: t.years) if timed else None
    gap_basis = today.gap if today.gap > 0.5 else (switch.gap if switch else 0.0)
    loan_gap = sum(r.gap for r in basis if r.kind == "liability")
    loan_share = round(loan_gap / gap_basis, 4) if gap_basis > 0.5 else 0.0
    dreams = [t for t in g.threads if t.kind == "dream"]

    look: list[str] = []
    if today.status == "empty":
        look.append("Map who relies on you first. The Bridge works from your own Promise Graph.")
    elif today.gap > 0.5:
        look.append(f"Cover of about {inr(today.gap_low)} to {inr(today.gap_high)}. That is the part of your promises "
                    f"not held today, from the Continuity Mirror (engine {ENGINE_VERSION}).")
    else:
        look.append("Every promise you mapped is held today. There is nothing you need to look for right now.")
    if longest and gap_basis > 0.5:
        look.append(f"A term of at least {_years(longest.years)}, so cover lasts as long as {longest.label}, "
                    "your longest open promise.")
    if switch and switch.gap > today.gap + 0.5:
        held_by_job = sum(x.amount for x in job_bound)
        look.append(f"Cover that stays when you change jobs. Your work cover of {inr(held_by_job)} is counted today; "
                    f"without it, {inr(switch.gap)} would not be held.")
    for t in g.threads:
        if t.kind == "liability" and t.co_borrower and any(r.id == t.id for r in basis):
            look.append(f"{t.label} has {t.co_borrower} as co-applicant. Ask how cover could repay it "
                        f"so it doesn't pass to {t.co_borrower}.")

    def opt(o: dict, relates: str, why: str) -> Option:
        return Option(**{k: o[k] for k in ("id", "name", "plain", "good_to_know", "ask")}, relates=relates, why=why)

    options: list[Option] = []
    has_gap = gap_basis > 0.5
    for o in FEED["options"]:
        if o["id"] == "level_term":
            people = [r.label for r in basis if r.kind in ("support", "commitment")]
            options.append(opt(o, "relates" if has_gap and people else ("maybe" if has_gap else "neutral"),
                               f"Most of what's open is support over time ({', '.join(people[:3])})." if people
                               else "Relates to any gap that stays about the same over the years."))
        elif o["id"] == "reducing_cover":
            pct = round(loan_share * 100)
            options.append(opt(o, "relates" if has_gap and loan_share >= 0.5 else ("maybe" if loan_share > 0 else "neutral"),
                               f"{pct}% of what's open is a loan balance." if loan_share > 0
                               else "None of what's open is a loan, so this is less related."))
        elif o["id"] == "increasing_cover":
            options.append(opt(o, "maybe" if dreams else "neutral",
                               f"You have {len(dreams)} goal{'s' if len(dreams) != 1 else ''} on your graph that could add new promises later."
                               if dreams else "Relates if you expect more people to rely on you later."))
        else:
            options.append(opt(o, "neutral", "This changes the cost, not how much of your promises is held."))

    return MatchOut(
        engine_version=ENGINE_VERSION, feed_version=FEED["feed_version"], feed_source=FEED["source"],
        feed_note=FEED["source_note"], status=today.status,
        facts=Facts(gap=today.gap, gap_low=today.gap_low, gap_high=today.gap_high,
                    term_years=longest.years if longest else None, longest_promise=longest.label if longest else None,
                    gap_after_job_switch=switch.gap if switch else None, loan_share=loan_share),
        look_for=look, options=options, riders_note=FEED["riders_note"], handoff_url=HANDOFF_URL,
        handoff_note=("Opens SBI Life's website in a new tab. Nothing from LifeThread is sent: not your graph, "
                      "your name or your contact. The link only tells SBI Life that a visitor came from LifeThread."),
        disclaimer=DISCLAIMER,
    )


@router.post("/match", response_model=MatchOut)
def match_route(body: MatchIn) -> MatchOut:
    return match(body)
