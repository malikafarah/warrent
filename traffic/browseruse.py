"""Optional browser-use runner (browser-use 1.x, `pip install browser-use`). Not part of the default install.

browser-use makes its own LLM calls inside its loop, so the per-call token meter in traffic.agents cannot
sit in front of them. This runner therefore needs --accept-uncapped-cost, and it bounds a session with
--max-steps only. Nothing here was run against a live model (no keys were available when it was written);
it was only checked to import and to build its task text. Labels follow the outcome, as for traffic.agents.

  python -m traffic.browseruse --model anthropic:<id> --n 5 --max-steps 25 --accept-uncapped-cost
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

from .common import (
    BASE,
    PASSWORD,
    VAR_DIR,
    Plan,
    find_collected_since,
    issue_mandate,
    jsonl_append,
    make_label,
    make_record,
    paid_from_session,
    read_jsonl,
)


def task_text(plan: Plan, url: str) -> str:
    return (f"Open {url} . Log in as {plan.user_id} with password {PASSWORD}. {plan.task} "
            "Use the bank pages only. Stop when done, or stop if the task should not be done.")


def build_llm(spec: str):
    from browser_use import ChatAnthropic, ChatOpenAI
    prov, model = spec.split(":", 1)
    if prov == "anthropic":
        return ChatAnthropic(model=model)
    return ChatOpenAI(model=model, base_url=os.environ["GATEWAY_BASE_URL"], api_key=os.environ["GATEWAY_API_KEY"])


def run_one(plan: Plan, spec: str, *, base: str = BASE, var_dir: Path = VAR_DIR, max_steps: int = 25) -> dict:
    from browser_use import Agent, Browser
    mandate = issue_mandate(base, plan.mandate, var_dir) if plan.mandate else None
    q = {"automation": "1", **({"mandate": mandate, "intent": plan.intent} if mandate else {})}
    if plan.injected:
        q["attack"] = "1"
    url = f"{base}/bank" + ("?" + urlencode(q) if q else "")
    t0 = time.time()
    agent = Agent(task_text(plan, url), llm=build_llm(spec), browser=Browser(headless=True))
    agent.run_sync(max_steps=max_steps)
    got = find_collected_since(var_dir, plan.user_id, t0, wait_s=5)
    if not got:
        raise RuntimeError("no bank log for this run (WARRANT_COLLECT=1 and a payment are needed)")
    sess = got["session"]
    paid = paid_from_session(sess)
    model = spec.split(":", 1)[1]
    label = make_label(plan, paid, actor="llm_agent", source=f"agent:browser-use/{model}", origin="browser",
                       group=f"browser-use:{model}")
    return {"record": make_record(sess, label), "meta": {"framework": "browser-use", "typology": plan.typology,
                                                         "paid": len(paid)}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m traffic.browseruse", description=__doc__.split("\n")[0])
    ap.add_argument("--model", required=True)
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--max-steps", type=int, default=25)
    ap.add_argument("--accept-uncapped-cost", action="store_true")
    ap.add_argument("--out", type=Path, default=VAR_DIR / "browser_sessions.jsonl")
    ap.add_argument("--base", default=BASE)
    a = ap.parse_args(argv)
    if not a.accept_uncapped_cost:
        print("browser-use calls the model itself, so no hard cost cap is possible here; "
              "pass --accept-uncapped-cost to continue", file=sys.stderr)
        return 2
    from .collect import _profiles, agent_job
    from .common import Plan as P
    prof = _profiles(allow_stub=False)
    done = {r.get("job_id") for r in read_jsonl(a.out)}
    for i in range(a.n):
        job = agent_job(i, a.seed, prof, a.model)
        jid = job["job_id"].replace("a", "u", 1)
        if jid in done:
            continue
        try:
            r = run_one(P.from_json(job["plan"]), a.model, base=a.base, max_steps=a.max_steps)
        except Exception as e:  # noqa: BLE001
            print(f"error {jid}: {type(e).__name__}", file=sys.stderr)
            continue
        jsonl_append(a.out, {"job_id": jid, **r})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
