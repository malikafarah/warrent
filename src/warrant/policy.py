"""Cost-optimal action under the brief's matrix.

Fraud cost is a share of the amount, legitimate cost is customer friction in rupees:
allow (1.0, 0), step_up (0.3, 20), hold (0.1, 150), block (0, 500). Minimising expected cost gives
allow if p < 20/(20+0.7A), step_up if p < 130/(130+0.2A), hold if p < 350/(350+0.1A), else block.
"""
from .contract import ACTIONS, Action

COST: dict[str, tuple[float, float]] = {
    "allow": (1.0, 0.0), "step_up": (0.3, 20.0), "hold": (0.1, 150.0), "block": (0.0, 500.0),
}


def cost(action: str, amount: float, fraud: float | bool) -> float:
    """Expected cost in rupees; `fraud` is a label (bool) or a fraud probability."""
    share, friction = COST[action]
    p = float(fraud)
    return p * share * amount + (1 - p) * friction


def thresholds(amount: float) -> dict[str, float]:
    a = max(amount, 0.0)
    return {"allow": 20 / (20 + 0.7 * a), "step_up": 130 / (130 + 0.2 * a), "hold": 350 / (350 + 0.1 * a)}


def decide(p: float, amount: float, *, breach: bool = False) -> Action:
    th = thresholds(amount)
    if p < th["allow"]:
        action: Action = "allow"
    elif p < th["step_up"]:
        action = "step_up"
    elif p < th["hold"]:
        action = "hold"
    else:
        action = "block"
    if breach and ACTIONS.index(action) < ACTIONS.index("hold"):
        return "hold"
    return action


def max_amount(action: str, p: float) -> float:
    """Largest total amount for which fraud probability p still stays under the cut-off of `action`."""
    if action == "block" or p <= 0:
        return float("inf")
    a, b = {"allow": (20, 0.7), "step_up": (130, 0.2), "hold": (350, 0.1)}[action]
    return a * (1 - p) / (b * p)
