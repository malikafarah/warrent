"""Shared synthetic 'world': customers, their payment history, and stated intents.
Amounts and payee habits stand in for PaySim; swap in PaySim rows when you have them."""
import json
from pathlib import Path
import numpy as np

DATA = Path(__file__).resolve().parent.parent / "data"

INTENTS = {   # stated intent -> (MCC, typical amount ₹, spread)
    "pay my electricity bill": ("4900", 1800, 0.4),
    "recharge my mobile":      ("4814", 399, 0.3),
    "order groceries":         ("5411", 2500, 0.5),
    "pay the rent":            ("6513", 18000, 0.2),
    "send money to family":    ("P2P", 5000, 0.7),
}


def build_users(n=200, seed=7):
    rng = np.random.default_rng(seed)
    users = {}
    for u in range(n):
        uid = f"U{u:04d}"
        payees = {}
        for intent, (mcc, amt, sd) in INTENTS.items():
            k = 1 if mcc != "P2P" else 2
            payees[mcc] = [f"{mcc}-{uid}-{j}" for j in range(k)]
        history = [{"payee": pe, "mcc": m, "amount": float(round(INTENTS[i][1] * rng.lognormal(0, INTENTS[i][2])))}
                   for i, (m, _, _) in INTENTS.items() for pe in payees[m]]   # every saved payee paid at least once
        for _ in range(int(rng.integers(15, 40))):
            intent = rng.choice(list(INTENTS))
            mcc, amt, sd = INTENTS[intent]
            history.append({"payee": str(rng.choice(payees[mcc])), "mcc": mcc,
                            "amount": float(round(amt * rng.lognormal(0, sd)))})
        users[uid] = {"payees": payees, "history": history}
    return users


def load_users():
    p = DATA / "users.json"
    if not p.exists():
        DATA.mkdir(exist_ok=True)
        json.dump(build_users(), open(p, "w"))
    return json.load(open(p))
