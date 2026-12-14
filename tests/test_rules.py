"""Safety rules from the proposal, as tests: a mandate breach is never allowed,
every decision has reasons, the policy cut-offs match the cost table."""
import json

import pytest

from warrant import mandate as M
from warrant.policy import ACTIONS, cost, decide, thresholds
from warrant.schema import Session
from warrant.scorer import Scorer

NOW = 1.75e9


def session(payee="4900-U0001-0", amount=1500, mandate=None, sid="t1"):
    return Session.model_validate({
        "session_id": sid, "user_id": "U0001", "mandate": mandate, "stated_intent": "pay my electricity bill",
        "events": [{"t": 0, "type": "page", "path": "/login"},
                   {"t": 5, "type": "payment", "payee": payee, "mcc": "4900", "amount": amount}]})


def test_thresholds_match_proposal():
    assert thresholds(10_000)["step_up"] == pytest.approx(0.061, abs=1e-3)   # "held at 0.06"
    assert thresholds(1_000)["step_up"] == pytest.approx(0.394, abs=1e-3)    # "... than a ₹1,000 one (0.39)"


@pytest.mark.parametrize("A", [100, 1_000, 10_000, 100_000])
@pytest.mark.parametrize("p", [0.001, 0.01, 0.05, 0.2, 0.5, 0.9])
def test_policy_is_cost_optimal(A, p):
    expected = lambda a: p * cost(a, A, 1) + (1 - p) * cost(a, A, 0)  # noqa: E731
    best = min(ACTIONS, key=expected)
    assert expected(decide(p, A)) == pytest.approx(expected(best))


def test_mandate_breach_never_allowed():
    tok = M.issue("U0001", 2000, ["4900-U0001-0"], ["4900"], now=NOW)
    for p in (0.0, 0.001):
        assert decide(p, 100, mandate_breach=True) not in ("allow", "step_up")
    mc = M.MandateChecker()
    _, reasons, would = mc.check(session(payee="ATTACKER", amount=1500, mandate=tok), now=NOW + 10)
    assert any(r.startswith("R07") for r in reasons) and would
    _, reasons, would = mc.check(session(amount=5000, mandate=tok, sid="t2"), now=NOW + 10)
    assert any(r.startswith("R06") for r in reasons)
    assert "allowed if the amount is ₹2,000 or less" in would
    _, reasons, _ = mc.check(session(mandate=tok, sid="t3"), now=NOW + 10)
    assert any(r.startswith("R10") for r in reasons)                         # same jti, new session = replay
    _, reasons, _ = mc.check(session(mandate=tok, sid="t4"), now=NOW + 999_999)
    assert any(r.startswith("R05") for r in reasons)


def test_tampered_mandate_rejected():
    tok = M.issue("U0001", 2000, ["4900-U0001-0"], ["4900"], now=NOW)
    head, body, sig = tok.split(".")
    import base64
    claims = json.loads(base64.urlsafe_b64decode(body + "=="))
    claims["max_amount"] = 10**9
    forged = head + "." + base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=") + "." + sig
    _, reasons, _ = M.MandateChecker().check(session(mandate=forged), now=NOW + 10)
    assert reasons == ["R04 mandate signature invalid"]


def test_scorer_end_to_end_has_reasons_and_is_fast():
    sc = Scorer()
    tok = M.issue("U0001", 2000, ["4900-U0001-0"], ["4900"], now=NOW)
    r = sc.score(session(payee="ATTACKER", mandate=tok, sid="e2e"), now=NOW + 10)
    assert r["action"] in ("hold", "block") and r["reasons"] and r["latency_ms"] < 500
    assert set(r) >= {"class", "trust", "action", "reasons", "would_pass", "latency_ms"}
