"""Open one honest agent and one hijacked agent on /bank for the live console.

  python -m traffic.demo --model anthropic:<id> --max-cost 1 --price-in 3 --price-out 15 [--headed]

The scenario is declared here (honest_agent, hijacked_agent). It says what was launched, not what Warrant
decided, and nothing is written to the dataset. The hijacked run shows the planted injection (attack=1).
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

from .agents import CostMeter, estimate, make_llm, run_agent
from .collect import _profiles
from .common import BASE, VAR_DIR
from .typologies import build_plan

SCENARIOS = {"honest_agent": "legit", "hijacked_agent": "injected_payee"}


def demo_plans(seed: int):
    prof = _profiles(allow_stub=True)
    rng = random.Random(f"demo:{seed}")
    uid = rng.choice(sorted(prof))
    return {sc: build_plan(random.Random(f"demo:{seed}:{sc}"), f"demo-{sc}", typ, prof[uid])
            for sc, typ in SCENARIOS.items()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m traffic.demo", description=__doc__.split("\n")[0])
    ap.add_argument("--model", required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--var-dir", type=Path, default=VAR_DIR)
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max-cost", type=float)
    ap.add_argument("--price-in", type=float)
    ap.add_argument("--price-out", type=float)
    a = ap.parse_args(argv)
    plans = demo_plans(a.seed)
    if a.dry_run:
        print(json.dumps(estimate(list(plans.values()), a.price_in, a.price_out), indent=2))
        return 0
    if a.max_cost is None:
        print("pass --max-cost with --price-in and --price-out", file=sys.stderr)
        return 2
    meter = CostMeter(a.max_cost, a.price_in, a.price_out)
    llm = make_llm(a.model)
    for sc, plan in plans.items():
        r = run_agent(plan, a.model, llm, base=a.base, var_dir=a.var_dir, meter=meter, scenario=sc,
                      headless=not a.headed)
        print(f"{sc}: {r['meta']['ended']}, paid {r['paid']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
