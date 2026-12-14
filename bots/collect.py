"""Step 11b - collect REAL labelled sessions by running browser bots against the live
mock bank many times. Output: data/real.jsonl (merged into training by warrant/train.py).

    python bots/collect.py --n 10

Add your volunteers' sessions the same way: they use /bank, and you write their
label ({"actor": "human", "group": "person-<id>"}) next to each session file.
"""
import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from playwright_bot import run  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "data"

PLANS = [  # mode, actor, hard_mode, fraud?, source
    ("plain", "bot", 0, False, "playwright-real"),
    ("humanlike", "bot", 4, False, "playwright-humanlike-real"),
    ("agentlike", "agent", 0, False, "scripted-agent-real"),
    ("agentlike", "agent", 0, True, "scripted-agent-real"),
]

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=8, help="runs per plan")
    a = ap.parse_args()
    out = open(DATA / "real.jsonl", "a")
    for mode, actor, hard, fraud, source in PLANS:
        for i in range(a.n):
            amount = random.choice([299, 450, 1200, 1800, 2500]) if not fraud else random.choice([6000, 9000, 15000])
            new_payee = f"mule{random.randint(100, 999)}@upi" if fraud else None
            sid = run(mode, amount, new_payee, return_sid=True)
            d = json.loads((DATA / "live" / f"{sid}.json").read_text())
            d.pop("result", None)
            d["label"] = {"actor": actor, "fraud": int(fraud), "source": source,
                          "attack": "injected_payee" if fraud else None, "hard_mode": hard,
                          "group": f"{source}-{i % 4}", "assistive": False}
            out.write(json.dumps(d) + "\n"); out.flush()
            print(source, "fraud" if fraud else "legit", sid)
