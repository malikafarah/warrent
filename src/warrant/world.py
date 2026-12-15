"""Deterministic synthetic customers: saved payees and payment history (stand-in for PaySim amounts)."""
import numpy as np

from .contract import Profile

SEED = 7
INTENTS = {  # stated intent -> (mcc, typical amount in rupees, log-spread)
    "pay my electricity bill": ("4900", 1800, 0.4),
    "recharge my mobile": ("4814", 399, 0.3),
    "order groceries": ("5411", 2500, 0.5),
    "pay the rent": ("6513", 18000, 0.2),
    "send money to family": ("P2P", 5000, 0.7),
}


def load_profiles(seed: int = SEED, n: int = 200) -> dict[str, Profile]:
    rng = np.random.default_rng(seed)
    out: dict[str, Profile] = {}
    for i in range(1, n + 1):
        uid = f"U{i:04d}"
        payees: dict[str, str] = {}
        for mcc, _, _ in INTENTS.values():
            for j in range(2 if mcc == "P2P" else 1):
                payees[f"{mcc}-{uid}-{j}"] = mcc
        spec = {m: (a, s) for m, a, s in INTENTS.values()}
        history = [(p, m, float(round(spec[m][0] * rng.lognormal(0, spec[m][1])))) for p, m in payees.items()]
        by_mcc: dict[str, list[str]] = {}
        for p, m in payees.items():
            by_mcc.setdefault(m, []).append(p)
        mccs = list(by_mcc)
        for _ in range(int(rng.integers(15, 40))):
            m = mccs[int(rng.integers(len(mccs)))]
            p = by_mcc[m][int(rng.integers(len(by_mcc[m])))]
            history.append((p, m, float(round(spec[m][0] * rng.lognormal(0, spec[m][1])))))
        out[uid] = Profile(user_id=uid, payees=payees, history=history)
    return out
