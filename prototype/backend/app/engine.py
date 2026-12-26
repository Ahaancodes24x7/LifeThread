"""Continuity Mirror engine.

Deterministic and versioned: the same graph, assumptions and scenario always give the same
numbers. No AI runs here. Every figure the app shows comes from this module.

need   = Σ support/commitment  PV(annual, years, r, g)   growing annuity at real rate k
       + Σ liabilities          outstanding
       + Σ final                amount
held   = credit-life cover goes to its own loan first, then group/personal cover and savings
         are allocated in priority order: liability → commitment → final → support
gap    = Σ unheld part of each thread
range  = gap evaluated at return ± 1 percentage point
dreams = shown on the graph, never counted: life cover protects what others rely on
"""
from .models import Anchor, Assumptions, MirrorRequest, MirrorResult, Scenario, Thread, ThreadResult

ENGINE_VERSION = "1.0.0"
PRIORITY = {"liability": 0, "commitment": 1, "final": 2, "support": 3}


def real_rate(return_pct: float, inflation_pct: float) -> float:
    return (1 + return_pct / 100) / (1 + inflation_pct / 100) - 1


def present_value(annual: float, years: float, return_pct: float, inflation_pct: float) -> float:
    """Value today of an amount paid every year for `years`, growing with inflation."""
    if annual <= 0 or years <= 0:
        return 0.0
    k = real_rate(return_pct, inflation_pct)
    if abs(k) < 1e-9:
        return annual * years
    return annual * (1 - (1 + k) ** -years) / k


def thread_need(t: Thread, a: Assumptions, return_pct: float | None = None) -> float:
    r = a.return_pct if return_pct is None else return_pct
    if t.kind in ("support", "commitment"):
        annual = t.amount * (12 if t.period == "month" else 1)
        return present_value(annual, t.years, r, a.inflation_pct)
    if t.kind == "liability":
        return t.outstanding
    if t.kind == "final":
        return t.amount
    return 0.0  # dream


def _counted_anchors(anchors: list[Anchor], scenario: Scenario) -> list[Anchor]:
    return [x for x in anchors if not (scenario.job_switch and x.kind == "group_cover" and x.ends_on_job_change)]


def _explain(t: Thread, need: float, a: Assumptions) -> str:
    if t.kind in ("support", "commitment"):
        per = "month" if t.period == "month" else "year"
        return (f"₹{t.amount:,.0f} a {per} for {t.years:g} years, growing at {a.inflation_pct:g}% "
                f"and discounted at {a.return_pct:g}%, is worth ₹{need:,.0f} today.")
    if t.kind == "liability":
        who = f" {t.co_borrower} would still owe it." if t.co_borrower else ""
        return f"Outstanding balance ₹{t.outstanding:,.0f}.{who}"
    return f"One-time amount ₹{t.amount:,.0f}."


def _run(req: MirrorRequest, return_pct: float) -> tuple[list[ThreadResult], float, float, list[str]]:
    a, s = req.assumptions, req.scenario
    counted = [t for t in req.graph.threads if t.kind != "dream"]
    anchors = _counted_anchors(req.graph.anchors, s)

    # 1. credit-life cover is tied to one loan; anything above the balance is not transferable
    pre: dict[str, float] = {}
    credit_total = 0.0
    for x in anchors:
        if x.kind != "credit_life" or not x.linked_thread_id:
            continue
        loan = next((t for t in counted if t.id == x.linked_thread_id and t.kind == "liability"), None)
        if loan is None:
            continue
        room = loan.outstanding - pre.get(loan.id, 0.0)
        use = min(x.amount, max(room, 0.0))
        pre[loan.id] = pre.get(loan.id, 0.0) + use
        credit_total += use

    # 2. general anchors in priority order
    pool = sum(x.amount for x in anchors if x.kind != "credit_life")
    results: list[ThreadResult] = []
    order = sorted(counted, key=lambda t: (PRIORITY[t.kind], req.graph.threads.index(t)))
    for t in order:
        need = thread_need(t, a, return_pct)
        held = min(need, pre.get(t.id, 0.0))
        take = min(pool, need - held)
        pool -= take
        held += take
        results.append(ThreadResult(
            id=t.id, label=t.label, kind=t.kind, need=round(need, 2), held=round(held, 2),
            gap=round(need - held, 2), held_fraction=round(held / need, 4) if need > 0 else 1.0,
            explain=_explain(t, need, a),
        ))
    excluded = [t.id for t in req.graph.threads if t.kind == "dream"]
    return results, credit_total + sum(x.amount for x in anchors if x.kind != "credit_life"), pool, excluded


def compute(req: MirrorRequest) -> MirrorResult:
    a = req.assumptions
    threads, counted, unused, excluded = _run(req, a.return_pct)
    total_need = sum(t.need for t in threads)
    gap = sum(t.gap for t in threads)
    lo, _, _, _ = _run(req, a.return_pct + 1)
    hi, _, _, _ = _run(req, max(0.0, a.return_pct - 1))

    notes: list[str] = []
    if req.scenario.job_switch and any(x.kind == "group_cover" and x.ends_on_job_change for x in req.graph.anchors):
        notes.append("Scenario: employer group cover is not counted because it ends when you leave the job.")
    if excluded:
        notes.append("Your own goals (dreams) are on the graph but not in this calculation.")
    if unused > 0 and gap == 0:
        notes.append("Your existing protection covers every promise you mapped.")
    notes.append("Life cover only. Health, motor and travel risks are not part of this. This is not a quote.")

    status = "empty" if not threads else ("held" if gap < 0.5 else "gap")
    return MirrorResult(
        engine_version=ENGINE_VERSION, status=status,
        total_need=round(total_need, 2), total_held=round(total_need - gap, 2), gap=round(gap, 2),
        gap_low=round(sum(t.gap for t in lo), 2), gap_high=round(sum(t.gap for t in hi), 2),
        anchors_counted=round(counted, 2), anchors_unused=round(unused, 2),
        threads=threads, excluded=excluded, notes=notes,
    )
