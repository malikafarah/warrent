"""Step 8 - cost-optimal policy.

Cost matrix (₹) reconstructed so that it reproduces the thresholds in the proposal;
replace with the exact table from the brief if it differs:
                 fraud      legitimate
    allow        A          0
    step_up      0.3 A      20
    hold         0.1 A      150
    block        0          500
Minimising expected cost gives:
    allow if p < 20/(20+0.7A); step-up if p < 130/(130+0.2A); hold if p < 350/(350+0.1A); else block
"""
ACTIONS = ["allow", "step_up", "hold", "block"]
COST = {"allow": (1.0, 0.0), "step_up": (0.3, 20.0), "hold": (0.1, 150.0), "block": (0.0, 500.0)}


def cost(action, A, fraud):
    a_mult, legit = COST[action]
    return a_mult * A if fraud else legit


def thresholds(A):
    return {"allow": 20 / (20 + 0.7 * A), "step_up": 130 / (130 + 0.2 * A), "hold": 350 / (350 + 0.1 * A)}


def decide(p, A, mandate_breach=False):
    th = thresholds(A)
    if p < th["allow"]:
        action = "allow"
    elif p < th["step_up"]:
        action = "step_up"
    elif p < th["hold"]:
        action = "hold"
    else:
        action = "block"
    if mandate_breach and action in ("allow", "step_up"):   # hard rule: a breach is never allowed
        action = "hold"
    return action


def max_amount_for(action_wanted, p):
    """'Say what would have passed': largest amount A for which p is below the cut-off."""
    if p <= 0:
        return float("inf")
    if action_wanted == "allow":
        return 20 * (1 - p) / (0.7 * p)
    if action_wanted == "step_up":
        return 130 * (1 - p) / (0.2 * p)
    return 350 * (1 - p) / (0.1 * p)
