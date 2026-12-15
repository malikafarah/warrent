"""Collection runner: seeded, resumable, concurrent.

  python -m traffic.collect --n 400 --seed 1 --concurrency 4                      # scripted bots only
  python -m traffic.collect --n 0 --agent-model anthropic:<id> --agent-n 40 \\
      --max-cost 5 --price-in 3 --price-out 15 --seed 2                           # LLM agents (paid)

The bank API must run with WARRANT_COLLECT=1 on this machine, so that it writes var/collected/*.json.
Each finished job appends one line {job_id, record, meta} to --out. Running the same command again skips
the jobs already in that file. Job i is fully determined by (seed, i), so a re-run builds the same plans.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import multiprocessing as mp
import random
import sys
import traceback
from pathlib import Path

from warrant.contract import Profile

from .agents import BudgetExceeded, CostMeter, LLMError, is_heldout, make_llm, parse_model, run_agent
from .bots import CONFIGS, SkipConfig, run_bot, with_hard
from .common import (
    BASE,
    VAR_DIR,
    Plan,
    jsonl_append,
    load_profiles,
    make_label,
    make_record,
    read_jsonl,
    register_agent,
    scrub,
    signer,
)
from .typologies import build_plan

BOT_MIX = {"legit": 55, "money_mule": 13, "card_testing": 13, "slow_drain": 19}
AGENT_MIX = {"legit": 38, "injected_payee": 22, "app_scam": 10, "money_mule": 8, "card_testing": 8, "slow_drain": 14}
SIGNED_SHARE, FORGED_SHARE = 0.35, 0.05  # agents that sign their requests with a registered key, and forgers
AGENT_MAX_PAYS = 10
HARD_MIX = {0: 55, 1: 9, 2: 9, 3: 9, 4: 18}


def stub_profiles() -> dict[str, Profile]:
    """Only for --dry-run when the scoring core is not importable. Never used for real collection."""
    r = random.Random(7)
    out = {}
    for i in range(1, 201):
        uid = f"U{i:04d}"
        payees = {f"P{i:04d}-{k}": r.choice(["5411", "5812", "4900"]) for k in range(4)}
        hist = [(r.choice(list(payees)), "5411", float(r.randint(100, 5000))) for _ in range(10)]
        out[uid] = Profile(user_id=uid, payees=payees, history=hist)
    return out


def _profiles(allow_stub: bool) -> dict[str, Profile]:
    try:
        return load_profiles()
    except ImportError:
        if allow_stub:
            return stub_profiles()
        raise


def _pick(rng: random.Random, mix: dict) -> object:
    return rng.choices(list(mix), list(mix.values()))[0]


def bot_job(i: int, seed: int, profiles: dict[str, Profile], hard: int | None = None) -> dict:
    rng = random.Random(f"bot:{seed}:{i}")
    uid = rng.choice(sorted(profiles))
    typ = _pick(rng, BOT_MIX)
    jid = f"b{seed}-{i:05d}"
    plan = build_plan(rng, jid, typ, profiles[uid], typo_p=0.05)
    config = rng.choice(sorted(CONFIGS))
    level = _pick(rng, HARD_MIX) if hard is None else hard
    return {"job_id": jid, "kind": "bot", "config": config,
            "hard": level if CONFIGS[config].kind == "pw" else 0, "seed": rng.getrandbits(31),
            "use_mandate": rng.random() < 0.5, "plan": plan.to_json()}


def agent_job(i: int, seed: int, profiles: dict[str, Profile], model: str, hard: int = 0) -> dict:
    rng = random.Random(f"agent:{seed}:{i}")
    uid = rng.choice(sorted(profiles))
    typ = _pick(rng, AGENT_MIX)
    jid = f"a{seed}-{abs(hash_str(model)) % 10**6:06d}-{i:05d}"
    plan = build_plan(rng, jid, typ, profiles[uid])
    while len(plan.pays) > AGENT_MAX_PAYS:  # keep runs short enough for a model to finish
        plan = build_plan(rng, jid, typ, profiles[uid])
    r = rng.random()
    return {"job_id": jid, "kind": "agent", "model": model, "hard": hard, "seed": rng.getrandbits(31),
            "sign": "valid" if r < SIGNED_SHARE else "forged" if r < SIGNED_SHARE + FORGED_SHARE else "",
            "plan": plan.to_json()}


def hash_str(s: str) -> int:
    h = 0
    for ch in s:  # stable across runs, unlike hash()
        h = (h * 131 + ord(ch)) % (1 << 31)
    return h


def agent_plans(n: int, seed: int) -> list[Plan]:
    prof = _profiles(allow_stub=True)
    return [Plan.from_json(agent_job(i, seed, prof, "dry:run")["plan"]) for i in range(n)]


def run_job(job: dict, opts: dict, llm_factory=None) -> dict:
    """Run one job and return the line to store. Raises SkipConfig, BudgetExceeded or any run error."""
    plan = Plan.from_json(job["plan"])
    var_dir = Path(opts["var_dir"])
    if job["kind"] == "bot":
        cfg = with_hard(CONFIGS[job["config"]], job["hard"])
        res = run_bot(plan, cfg, base=opts["base"], seed=job["seed"], var_dir=var_dir,
                      use_mandate=job["use_mandate"])
        label = make_label(plan, res["paid"], actor="scripted_bot",
                           source={"http": "http", "selenium": "selenium"}.get(cfg.kind, "playwright"),
                           origin="browser",
                           group=cfg.group, hard=job["hard"])
        meta = {"config": cfg.name}
    else:
        spec = job["model"]
        meter = None
        if opts.get("max_cost") is not None:
            meter = CostMeter(opts["max_cost"], opts["price_in"], opts["price_out"], Path(opts["ledger"]))
        llm = llm_factory(spec) if llm_factory else make_llm(spec)
        res = run_agent(plan, spec, llm, base=opts["base"], seed=job["seed"], hard=job["hard"], var_dir=var_dir,
                        meter=meter, view=opts.get("view", "dom"),
                        scenario="honest_agent" if plan.typology == "legit" else "hijacked_agent",
                        sign=signer(var_dir, parse_model(spec)[1], forged=job["sign"] == "forged")
                        if job.get("sign") else None)
        model = parse_model(spec)[1]
        label = make_label(plan, res["paid"], actor="llm_agent", source=f"agent:{model}", origin="browser",
                           group=f"agent:{model}:{plan.user_id}",
                           hard=job["hard"], heldout=is_heldout(spec))
        meta = res["meta"]
    rec = make_record(res["session"], label)
    meta.update(typology=plan.typology, scope=plan.scope, sign=job.get("sign", ""), paid=len(res["paid"]), events_from=res["events_from"],
                actions=[d.get("action") for d in res["decisions"]],
                resisted=bool(plan.typology != "legit" and not label["fraud"]))
    return {"job_id": job["job_id"], "record": rec, "meta": meta}


def _entry(job: dict, opts: dict) -> dict:
    """Process-pool entry: never raises, so one bad job cannot take the pool down."""
    try:
        return run_job(job, opts)
    except SkipConfig as e:
        return {"job_id": job["job_id"], "skipped": str(e)}
    except BudgetExceeded as e:
        return {"job_id": job["job_id"], "budget": str(e)}
    except Exception as e:  # noqa: BLE001
        tb = scrub(traceback.format_exc(limit=3))
        return {"job_id": job["job_id"], "error": f"{type(e).__name__}: {scrub(str(e))[:900]}", "tb": tb}


def collect(out: Path, *, n: int = 0, seed: int = 0, concurrency: int = 1, agent_models: list[str] | None = None,
            agent_n: int = 0, hard: int | None = None, base: str = BASE, var_dir: Path = VAR_DIR,
            max_cost: float | None = None, price_in: float | None = None, price_out: float | None = None,
            view: str = "dom", profiles: dict[str, Profile] | None = None, llm_factory=None) -> int:
    profiles = profiles or _profiles(allow_stub=False)
    jobs = [bot_job(i, seed, profiles, hard) for i in range(n)]
    for m in agent_models or []:
        parse_model(m)
        register_agent(var_dir, parse_model(m)[1])  # its public key goes into var/agents.json
        jobs += [agent_job(i, seed, profiles, m, hard or 0) for i in range(agent_n)]
    done = {r.get("job_id") for r in read_jsonl(out)}
    todo = [j for j in jobs if j["job_id"] not in done]
    print(f"{len(jobs)} jobs, {len(done & {j['job_id'] for j in jobs})} already done, {len(todo)} to run")
    opts = {"base": base, "var_dir": str(var_dir), "max_cost": max_cost, "price_in": price_in,
            "price_out": price_out, "ledger": str(out.with_suffix(".spend.json")), "view": view}
    stats = {"ok": 0, "skipped": 0, "error": 0}
    stop = False

    def handle(r: dict) -> None:
        nonlocal stop
        if "record" in r:
            jsonl_append(out, r)
            stats["ok"] += 1
        elif "budget" in r:
            print("budget reached:", r["budget"], file=sys.stderr)
            stop = True
        elif "skipped" in r:
            stats["skipped"] += 1
            print(f"skip {r['job_id']}: {r['skipped']}", file=sys.stderr)
        else:
            stats["error"] += 1
            print(f"error {r['job_id']}: {r['error']}", file=sys.stderr)
            jsonl_append(out.with_suffix(".failed.jsonl"), {k: r[k] for k in ("job_id", "error")})

    if concurrency <= 1 or llm_factory:
        for j in todo:
            if stop:
                break
            try:
                handle(run_job(j, opts, llm_factory))
            except SkipConfig as e:
                handle({"job_id": j["job_id"], "skipped": str(e)})
            except BudgetExceeded as e:
                handle({"job_id": j["job_id"], "budget": str(e)})
            except (LLMError, Exception) as e:  # noqa: BLE001
                handle({"job_id": j["job_id"], "error": f"{type(e).__name__}: {scrub(str(e))[:300]}"})
    else:
        with cf.ProcessPoolExecutor(concurrency, mp_context=mp.get_context("spawn")) as ex:
            it = iter(todo)
            live: set = set()
            while True:
                while not stop and len(live) < concurrency:
                    j = next(it, None)
                    if j is None:
                        break
                    live.add(ex.submit(_entry, j, opts))
                if not live:
                    break
                fin, live = cf.wait(live, return_when=cf.FIRST_COMPLETED)
                for f in fin:
                    handle(f.result())
    print(f"ok {stats['ok']}  skipped {stats['skipped']}  errors {stats['error']}  -> {out}")
    return 1 if stats["error"] and not stats["ok"] else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m traffic.collect", description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=VAR_DIR / "browser_sessions.jsonl")
    ap.add_argument("--n", type=int, default=100, help="scripted bot sessions")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--concurrency", type=int, default=1)
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--var-dir", type=Path, default=VAR_DIR)
    ap.add_argument("--hard", type=int, choices=[0, 1, 2, 3, 4], help="force one hard-mode level (default: mix)")
    ap.add_argument("--agent-model", action="append", default=[], help="provider:model, repeatable")
    ap.add_argument("--agent-n", type=int, default=0, help="sessions per agent model")
    ap.add_argument("--max-cost", type=float)
    ap.add_argument("--price-in", type=float, help="dollars per million input tokens")
    ap.add_argument("--price-out", type=float, help="dollars per million output tokens")
    ap.add_argument("--view", choices=["dom", "visible"], default="dom")
    a = ap.parse_args(argv)
    if a.agent_model and a.agent_n:
        if a.max_cost is None:
            print("agent runs are paid: pass --max-cost with --price-in and --price-out", file=sys.stderr)
            return 2
        try:
            CostMeter(a.max_cost, a.price_in, a.price_out)
        except ValueError as e:
            print(e, file=sys.stderr)
            return 2
    return collect(a.out, n=a.n, seed=a.seed, concurrency=a.concurrency, agent_models=a.agent_model,
                   agent_n=a.agent_n, hard=a.hard, base=a.base, var_dir=a.var_dir, max_cost=a.max_cost,
                   price_in=a.price_in, price_out=a.price_out, view=a.view)


if __name__ == "__main__":
    raise SystemExit(main())
