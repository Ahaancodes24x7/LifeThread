"""Phase 2 Promise Stories: short, emotionally honest stories built from the user's own Promise Graph.

Stateless: the graph is sent, the story comes back, nothing is stored.

Each story follows one thread and has four scenes:
  today   - the promise as the person relying on it lives it
  cut     - (opt-in in the player) a plain ledger of what this promise needs, what is held, what is not
  replay  - the same day with the thread held. Always follows the cut; leaving during the cut jumps here.
  close   - next steps. No product, no price, no insurer.

Fact binding: every number shown is a {fN} placeholder bound to a Fact that says where it came from:
  said     - the user's own words (quote kept), and the value really appears in that quote
  entered  - a value the user typed into their graph
  engine   - computed by the Continuity Mirror (engine version and explanation kept)
`check_story` enforces this; a scene with a number outside a placeholder is a bug and fails the request.
"""
from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, Field

from . import ai
from .engine import ENGINE_VERSION, compute
from .extract import amounts_in
from .models import Assumptions, Graph, MirrorRequest, Scenario, Thread

TEMPLATES_VERSION = "templates-v1"


class Fact(BaseModel):
    id: str
    display: str
    value: float
    source: Literal["said", "entered", "engine"]
    quote: Optional[str] = None
    note: str


class LedgerRow(BaseModel):
    label: str
    fact: str


class Scene(BaseModel):
    id: str
    kind: Literal["today", "cut", "replay", "close"]
    title: str
    text: str
    rows: list[LedgerRow] = []
    steps: list[str] = []
    facts: list[str] = []


class Story(BaseModel):
    thread_id: str
    thread_label: str
    who: str
    held: bool
    scenes: list[Scene]
    facts: dict[str, Fact]


class StoriesRequest(BaseModel):
    graph: Graph
    assumptions: Assumptions = Assumptions()
    narrate_ai: bool = False


class StoriesOut(BaseModel):
    engine_version: str
    narrator: str
    fallback_reason: Optional[str] = None
    ai_sent: list[str] = Field(default_factory=list)  # what left the server, when narration was used
    stories: list[Story]


# ---------------------------------------------------------------- formatting

def _indian_commas(n: int) -> str:
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def inr(v: float) -> str:
    v = round(v)
    if v >= 10_000_000:
        return f"₹{v / 10_000_000:.2f}".rstrip("0").rstrip(".") + " crore"
    if v >= 100_000:
        return f"₹{v / 100_000:.1f}".rstrip("0").rstrip(".") + " lakh"
    return "₹" + _indian_commas(int(v))


def _years(v: float) -> str:
    n = round(v, 1)
    n_txt = str(int(n)) if n == int(n) else str(n)
    return f"{n_txt} year" + ("" if n == 1 else "s")


# ---------------------------------------------------------------- building

class _Facts:
    def __init__(self) -> None:
        self.items: dict[str, Fact] = {}

    def _add(self, **kw) -> str:
        fid = f"f{len(self.items) + 1}"
        self.items[fid] = Fact(id=fid, **kw)
        return fid

    def user_value(self, value: float, display: str, t: Thread, what: str) -> str:
        """A value from the graph: 'said' if the user's own words contain it, else 'entered'."""
        if t.source and any(abs(value - a) < 0.5 for a in amounts_in(t.source)):
            return self._add(display=display, value=value, source="said", quote=t.source,
                             note=f"{what}, in your own words.")
        return self._add(display=display, value=value, source="entered", note=f"{what}, as you entered it.")

    def years(self, t: Thread) -> str:
        if t.source and re.search(rf"\b{int(t.years)}\b", t.source):
            return self._add(display=_years(t.years), value=t.years, source="said", quote=t.source,
                             note="How long, in your own words.")
        return self._add(display=_years(t.years), value=t.years, source="entered", note="How long, as you entered it.")

    def engine(self, value: float, note: str) -> str:
        return self._add(display=inr(value), value=value, source="engine",
                         note=f"{note} Continuity Mirror engine {ENGINE_VERSION}.")


def _who(t: Thread) -> str:
    return (t.who or t.label).strip()


def _story(t: Thread, owner: str, res_now, res_switch, a: Assumptions) -> Story:
    F = _Facts()
    who = _who(t)
    per = "month" if t.period == "month" else "year"

    # --- today: the promise as the person relying on it lives it
    if t.kind == "support":
        f_amt = F.user_value(t.amount, inr(t.amount), t, f"What you send each {per}")
        text = f"Every {per}, {{{f_amt}}} from {owner} reaches {who}. It is part of how the household plans."
        today_facts = [f_amt]
        if t.years:
            f_y = F.years(t)
            text += f" {owner} means to keep it going for {{{f_y}}}."
            today_facts.append(f_y)
    elif t.kind == "commitment":
        f_amt = F.user_value(t.amount, inr(t.amount), t, "What you promised" + (f" each {per}" if t.years else ""))
        text = f"{who} is counting on {owner}'s promise: {{{f_amt}}}" + (f" a {per}" if t.years else "") + "."
        today_facts = [f_amt]
        if t.years:
            f_y = F.years(t)
            text += f" It runs for {{{f_y}}}."
            today_facts.append(f_y)
    elif t.kind == "liability":
        f_amt = F.user_value(t.outstanding, inr(t.outstanding), t, "What is still owed")
        text = f"{t.label}: {{{f_amt}}} is still owed, and {owner} pays it down from each salary."
        if t.co_borrower:
            text += f" {t.co_borrower.strip()} signed for it too."
        today_facts = [f_amt]
    else:  # final
        f_amt = F.user_value(t.amount, inr(t.amount), t, "The amount you set aside")
        text = f"{owner} has put {{{f_amt}}} on the list for {t.label.lower()}, so no one has to arrange it in a hurry."
        today_facts = [f_amt]
    scenes = [Scene(id=f"{t.id}:today", kind="today", title=f"Today, for {who}", text=text, facts=today_facts)]

    # --- cut: a plain ledger, no drama
    need = F.engine(res_now.need, f"What this promise needs in today's money ({res_now.explain})")
    held = F.engine(res_now.held, "Existing cover the engine counted for this promise.")
    gap = F.engine(res_now.gap, "The part not yet held.")
    rows = [LedgerRow(label="This promise needs, in today's money", fact=need),
            LedgerRow(label="Already held by cover you counted", fact=held),
            LedgerRow(label="Not yet held", fact=gap)]
    cut_facts = [need, held, gap]
    if res_switch is not None and abs(res_switch.gap - res_now.gap) >= 1:
        sw = F.engine(res_switch.gap, "Not yet held if you change jobs and employer cover ends.")
        rows.append(LedgerRow(label="Not yet held after a job switch", fact=sw))
        cut_facts.append(sw)
    subject = {"liability": f"the {t.label}", "final": t.label.lower()}.get(t.kind, who)
    cut_text = f"If {owner}'s income stopped today, this is where things would stand for {subject}."
    scenes.append(Scene(id=f"{t.id}:cut", kind="cut", title="The continuity check", text=cut_text,
                        rows=rows, facts=cut_facts))

    # --- replay: the same day, thread held
    if t.kind == "support":
        rtext = (f"With this thread held, {{{today_facts[0]}}} still reaches {who} every {per}, "
                 f"and the household's plans stay their own.")
        rfacts = [today_facts[0]]
    elif t.kind == "commitment":
        rtext = f"With this thread held, the promise to {who} is kept: {{{today_facts[0]}}}, as {owner} said."
        rfacts = [today_facts[0]]
    elif t.kind == "liability":
        rtext = f"With this thread held, the {{{today_facts[0]}}} balance is cleared"
        rtext += f", and {t.co_borrower.strip()} is not left holding it." if t.co_borrower else " in full."
        rfacts = [today_facts[0]]
    else:
        rtext = f"With this thread held, {{{today_facts[0]}}} is ready when it is needed. Nobody has to find it."
        rfacts = [today_facts[0]]
    scenes.append(Scene(id=f"{t.id}:replay", kind="replay", title="The same day, thread held", text=rtext, facts=rfacts))

    # --- close: next steps, no product
    steps = [f"Talk it through with {who}: are these numbers still right?",
             "Look again after a job change, a new loan, or a new person relying on you."]
    if res_now.gap >= 1:
        steps.append("If you want help holding the rest, a licensed adviser can walk you through options. "
                     "LifeThread doesn't sell anything here.")
    else:
        steps.append("This thread is already held by the cover you counted. Keep that cover in view.")
    scenes.append(Scene(id=f"{t.id}:close", kind="close", title="What you could do next",
                        text="A few small steps, whenever you are ready.", steps=steps))

    return Story(thread_id=t.id, thread_label=t.label, who=who, held=res_now.gap < 1, scenes=scenes, facts=F.items)


# ---------------------------------------------------------------- validation

PH = re.compile(r"\{(f\d{1,2})\}")


def _names(story: Story, owner: str, t: Thread) -> list[str]:
    return [n for n in {owner, story.who, t.label, t.label.lower(), (t.co_borrower or "").strip()} if n]


def _strip(text: str, names: list[str]) -> str:
    out = PH.sub("", text)
    for n in sorted(names, key=len, reverse=True):
        out = out.replace(n, "")
    return out


def check_story(story: Story, owner: str, t: Thread) -> None:
    """Raise ValueError if any number is shown without a bound, sourced fact."""
    names = _names(story, owner, t)
    for sc in story.scenes:
        used = set(PH.findall(sc.text)) | {r.fact for r in sc.rows}
        if used != set(sc.facts):
            raise ValueError(f"{sc.id}: placeholders and facts differ")
        for fid in used:
            if fid not in story.facts:
                raise ValueError(f"{sc.id}: unknown fact {fid}")
        for chunk in [sc.text, sc.title, *[r.label for r in sc.rows], *sc.steps]:
            if re.search(r"\d|₹", _strip(chunk, names)):
                raise ValueError(f"{sc.id}: number outside a fact")
    for f in story.facts.values():
        if f.source == "said":
            if not f.quote:
                raise ValueError(f"{f.id}: said without a quote")
            if f.display.startswith("₹") and not any(abs(f.value - a) < 0.5 for a in amounts_in(f.quote)):
                raise ValueError(f"{f.id}: value not in quote")


# ---------------------------------------------------------------- entry point

def compose(req: StoriesRequest) -> StoriesOut:
    g = req.graph
    owner = (g.owner or "You").strip() or "You"
    now = compute(MirrorRequest(graph=g, assumptions=req.assumptions, scenario=Scenario(job_switch=False)))
    has_group = any(a.kind == "group_cover" and a.ends_on_job_change for a in g.anchors)
    switch = compute(MirrorRequest(graph=g, assumptions=req.assumptions, scenario=Scenario(job_switch=True))) \
        if has_group else None
    by_now = {r.id: r for r in now.threads}
    by_sw = {r.id: r for r in switch.threads} if switch else {}

    stories: list[Story] = []
    threads: dict[str, Thread] = {}
    for t in g.threads:
        if t.kind == "dream" or t.id not in by_now or by_now[t.id].need <= 0:
            continue
        s = _story(t, owner, by_now[t.id], by_sw.get(t.id), req.assumptions)
        check_story(s, owner, t)
        stories.append(s)
        threads[t.id] = t
    # open on the thread with the largest part not yet held
    stories.sort(key=lambda s: -next(r.gap for r in now.threads if r.id == s.thread_id))

    out = StoriesOut(engine_version=ENGINE_VERSION, narrator=TEMPLATES_VERSION, stories=stories)
    if req.narrate_ai and stories:
        if not ai.available():
            out.fallback_reason = "AI narration isn't set up on this server, so the standard wording is shown."
            return out
        scenes = [{"id": sc.id, "text": sc.text, "facts": sc.facts}
                  for s in stories for sc in s.scenes if sc.kind in ("today", "replay")]
        try:
            new = ai.narrate(scenes)
        except ai.AIUnavailable as e:
            out.fallback_reason = f"{e} The standard wording is shown."
            return out
        out.ai_sent = ["scene wording with names", "no amounts (numbers stay as placeholders)"]
        changed = 0
        for s in stories:
            t = threads[s.thread_id]
            for sc in s.scenes:
                if sc.id in new:
                    old = sc.text
                    sc.text = new[sc.id]
                    try:
                        check_story(s, owner, t)
                        changed += 1
                    except ValueError:
                        sc.text = old
        out.narrator = f"claude ({ai.MODEL}) + fact check" if changed else TEMPLATES_VERSION
        if not changed:
            out.fallback_reason = "The AI wording didn't pass the fact check, so the standard wording is shown."
    return out
