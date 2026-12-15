import pytest

from warrant.policy import COST, cost, decide, max_amount, thresholds


def test_round1_examples():
    assert thresholds(10_000)["step_up"] == pytest.approx(0.061, abs=1e-3)
    assert thresholds(1_000)["step_up"] == pytest.approx(0.394, abs=1e-3)
    assert decide(0.07, 10_000) == "hold"
    assert decide(0.07, 1_000) == "step_up"


def test_cost_table():
    assert COST["block"] == (0.0, 500.0)
    assert cost("allow", 1000, True) == 1000 and cost("allow", 1000, False) == 0
    assert cost("step_up", 1000, True) == 300 and cost("step_up", 1000, False) == 20
    assert cost("hold", 1000, True) == 100 and cost("hold", 1000, False) == 150
    assert cost("block", 1000, True) == 0 and cost("block", 1000, False) == 500


@pytest.mark.parametrize("amount", [1, 500, 5_000, 90_000])
@pytest.mark.parametrize("p", [0.0, 0.001, 0.02, 0.1, 0.4, 0.8, 0.999])
def test_decision_is_the_cheapest_action(p, amount):
    chosen = decide(p, amount)
    best = min(COST, key=lambda a: cost(a, amount, p))
    assert cost(chosen, amount, p) == pytest.approx(cost(best, amount, p))


@pytest.mark.parametrize("p", [0.0, 0.2, 0.9, 1.0])
def test_breach_is_never_allow_or_step_up(p):
    assert decide(p, 1.0, breach=True) in ("hold", "block")
    assert decide(0.0, 0.0, breach=True) == "hold"


def test_max_amount_is_the_edge_of_allow():
    p = 0.01
    edge = max_amount("allow", p)
    assert decide(p, edge * 0.99) == "allow" and decide(p, edge * 1.01) != "allow"
    assert max_amount("allow", 0.0) == float("inf")
