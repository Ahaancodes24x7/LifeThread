import math

from app.engine import compute, present_value
from app.models import Anchor, Assumptions, Graph, MirrorRequest, Scenario, Thread
from app.sample import RITIKA


def run(graph, job=False, infl=6.0, ret=7.0):
    return compute(MirrorRequest(graph=graph, assumptions=Assumptions(inflation_pct=infl, return_pct=ret),
                                 scenario=Scenario(job_switch=job)))


def test_pv_equal_rates_is_simple_sum():
    assert present_value(100000, 10, 6, 6) == 1_000_000


def test_pv_growing_annuity_formula():
    k = 1.07 / 1.06 - 1
    expected = 144000 * (1 - (1 + k) ** -15) / k
    assert math.isclose(present_value(144000, 15, 7, 6), expected)


def test_pv_zero_inputs():
    assert present_value(0, 10, 7, 6) == 0
    assert present_value(1000, 0, 7, 6) == 0


def test_ritika_today_matches_proposal():
    r = run(RITIKA)
    assert r.status == "gap"
    assert 30.4e5 < r.total_need < 30.8e5          # ≈ ₹30.6 lakh
    assert 18.9e5 < r.gap < 19.3e5                  # ≈ ₹19.1 lakh
    assert round(r.total_held / r.total_need * 100) == 38


def test_ritika_job_switch_drops_group_cover():
    r = run(RITIKA, job=True)
    assert 28.9e5 < r.gap < 29.3e5                  # ≈ ₹29.1 lakh
    assert round(r.total_held / r.total_need * 100) == 5
    assert any("group cover is not counted" in n for n in r.notes)


def test_priority_order_loan_first():
    r = run(RITIKA, job=True)  # only ₹1.5L savings left
    by_id = {t.id: t for t in r.threads}
    assert by_id["loan"].held == 150000
    assert by_id["fees"].held == 0 and by_id["home"].held == 0
    assert [t.kind for t in r.threads] == ["liability", "commitment", "final", "support"]


def test_dreams_excluded():
    r = run(RITIKA)
    assert r.excluded == ["dream"]
    assert all(t.id != "dream" for t in r.threads)


def test_credit_life_applies_to_its_own_loan_only():
    g = Graph(threads=[Thread(id="loan", kind="liability", label="Loan", outstanding=500000),
                       Thread(id="ma", kind="support", label="Ma", amount=10000, period="month", years=5)],
              anchors=[Anchor(id="cl", kind="credit_life", label="CL", amount=800000, linked_thread_id="loan")])
    r = run(g)
    by_id = {t.id: t for t in r.threads}
    assert by_id["loan"].gap == 0
    assert by_id["ma"].held == 0                    # the extra ₹3L of credit-life does not spill over
    assert r.anchors_unused == 0


def test_credit_life_frees_general_cover():
    g = Graph(threads=[Thread(id="loan", kind="liability", label="Loan", outstanding=500000),
                       Thread(id="f", kind="final", label="Final", amount=100000)],
              anchors=[Anchor(id="cl", kind="credit_life", label="CL", amount=500000, linked_thread_id="loan"),
                       Anchor(id="s", kind="savings", label="S", amount=100000)])
    r = run(g)
    assert r.gap == 0 and r.status == "held"


def test_zero_gap_and_unused_note():
    g = Graph(threads=[Thread(id="f", kind="final", label="Final", amount=100000)],
              anchors=[Anchor(id="s", kind="savings", label="S", amount=500000)])
    r = run(g)
    assert r.status == "held" and r.gap == 0 and r.anchors_unused == 400000
    assert any("covers every promise" in n for n in r.notes)


def test_empty_graph():
    r = run(Graph())
    assert r.status == "empty" and r.gap == 0


def test_range_brackets_gap():
    r = run(RITIKA)
    assert r.gap_low < r.gap < r.gap_high           # higher return → smaller PV → smaller gap


def test_deterministic():
    assert run(RITIKA).model_dump() == run(RITIKA).model_dump()


def test_job_switch_keeps_personal_cover():
    g = Graph(threads=[Thread(id="f", kind="final", label="Final", amount=100000)],
              anchors=[Anchor(id="p", kind="personal_cover", label="Term", amount=100000)])
    assert run(g, job=True).gap == 0
