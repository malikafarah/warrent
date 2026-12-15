"""python -m eval.run: score the test split, compute every metric, write eval/results.json and eval/RESULTS.md."""
import argparse
import json
import os
import tempfile
import time
import warnings
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from eval import leakage
from eval.frame import REAL, build_frame
from eval.metrics import CLASSES, cost_per_1000
from eval.replay import REPLAY_RULE, replay_all
from eval.rows import ORIGINS, metric_rows
from eval.specs import ABLATION_BASES, _std, _test, build_specs
from warrant.contract import Decision, Record

ROOT = Path(__file__).resolve().parent.parent
ABLATIONS = {
    "traps": "canary and paired-page traps",
    "mandate": "mandate check",
    "payee_fit": "payee fit to the stated intent",
    "fingerprint": "browser fingerprint",
}
POLICIES = {"allow_all": "Allow all", "round1_rule": "Round 1 rule (new payee and over Rs 5,000: hold)",
            "strong_rule": "Strong rule (breach or unlisted new payee: block)", "action": "Warrant"}


def load_records(path: Path) -> list[Record]:
    with path.open() as f:
        return [Record.model_validate_json(line) for line in f if line.strip()]


# ---- defaults that need the scoring core; tests pass fakes instead ----

def default_parts(keys_dir: Path, seed: int = 0):
    from warrant import policy
    from warrant.mandate import KeyStore, MemoryLedger
    from warrant.scorer import Scorer
    from warrant.train import mandate_now, split
    from warrant.world import load_profiles

    profiles = load_profiles()
    keys = KeyStore(keys_dir)

    def make_scorer(model_dir):
        return Scorer(model_dir, profiles, keys, MemoryLedger())

    return {"profiles": profiles, "make_scorer": make_scorer, "split_fn": split, "cost_fn": policy.cost,
            "cost_matrix": _jsonable(getattr(policy, "COST", None)), "now_fn": mandate_now,
            "feature_fn": default_features(profiles), "trainer": default_trainer(profiles, keys, seed)}


def default_features(profiles):
    from warrant.contract import Profile
    from warrant.features import FRAUD_BEHAVIOUR, behaviour, risk
    from warrant.intent import IntentFit
    fit = IntentFit(profiles)

    def fn(rec: Record, dec: Decision):
        s = rec.session
        beh = behaviour(s)
        prof = profiles.get(s.user_id) or Profile(user_id=s.user_id, payees={}, history=[])
        return beh, {**risk(s, prof, dec.mandate, fit), **{k: beh[k] for k in FRAUD_BEHAVIOUR}}

    return fn


def default_trainer(profiles, keys, seed: int):
    """Retrain without one feature group by neutralising it inside warrant.train's feature step.

    The neutral values are the ones Scorer.score(ablate=...) uses, so a retrained model and the inference
    switch remove the same inputs. warrant.train itself is not edited.
    """
    def trainer(train: list[Record], out_dir: Path, ablation: str) -> bool:
        from unittest import mock

        import warrant.train as T
        from warrant.contract import MandateResult

        real_behaviour, real_risk = T.behaviour, T.risk

        def behaviour(s):
            b = real_behaviour(s)
            if ablation == "fingerprint":
                b = {k: (-1.0 if k.startswith("fp_") else v) for k, v in b.items()}
            if ablation == "traps":
                b["canary_hit"], b["probe_ratio"] = 0.0, -1.0
            return b

        patches = {"behaviour": behaviour}
        if ablation == "mandate":
            patches["check"] = lambda *a, **k: MandateResult()
        if ablation == "payee_fit":
            patches["risk"] = lambda s, p, m, fit: real_risk(s, p, m, None)
        with mock.patch.multiple(T, **patches):
            bundle = T.fit(train, profiles, keys, seed)
        T.save(bundle, out_dir, {"ablation": ablation})
        return True

    return trainer


def _jsonable(x):
    try:
        return json.loads(json.dumps(x, default=str))
    except (TypeError, ValueError):
        return None


# ---- the run ----

SCORER_NAME = {"payee_fit": "intent"}  # our ablation name -> the name Scorer.score(ablate=...) takes


def score_all(scorer, items, now_fn, ablate=()) -> list[Decision]:
    """Whole-session decisions only. Never writes to the ledger."""
    return [scorer.score(rec.session, now_fn(rec), ablate=ablate) for _, rec in items]


def dataset_counts(records: list[Record], splits: dict[str, int]) -> dict:
    d = {"total": len(records), "split": splits, "origin": {}, "actor": {}, "fraud": {}, "groups": {}}
    for r in records:
        o = r.label.origin
        d["origin"][o] = d["origin"].get(o, 0) + 1
        d["actor"].setdefault(o, {}).setdefault(r.label.actor, 0)
        d["actor"][o][r.label.actor] += 1
        d["fraud"].setdefault(o, {"fraud": 0, "legitimate": 0})["fraud" if r.label.fraud else "legitimate"] += 1
        d["groups"].setdefault(o, set()).add(r.label.group)
    d["groups"] = {o: len(g) for o, g in d["groups"].items()}
    return d


def run_eval(records: list[Record], *, make_scorer, split_fn, cost_fn, profiles, model_dir: Path,
             feature_fn=None, trainer=None, cost_matrix=None, n_boot: int = 1000, seed: int = 0,
             now_fn: Callable[[Record], float | None] | None = None, ablate: bool = True) -> dict:
    now_fn = now_fn or (lambda r: None)
    warnings.filterwarnings("ignore")
    train, test, held = split_fn(records)
    tagged = [("train", r) for r in train] + [("test", r) for r in test] + [("heldout", r) for r in held]
    scored_items = [t for t in tagged if t[0] != "train"]
    train_sources = {r.label.source for r in train}
    train_attacks = {r.label.attack for r in train if r.label.attack}
    notes, warns = [], []

    scorer = make_scorer(model_dir)
    replays = replay_all(scorer, scored_items, now_fn)
    decisions = [rp.full for rp in replays]
    frame = build_frame([(s, r, rp) for (s, r), rp in zip(scored_items, replays, strict=True)], profiles,
                        train_sources, train_attacks, cost_fn)
    specs = build_specs()
    rows = metric_rows(frame, specs, n_boot=n_boot, seed=seed)
    by_id = {r["id"]: r for r in rows}

    tables = {"split_audit": split_audit(train, test, held, train_sources, train_attacks),
              "cost_matrix": cost_matrix, "cost": cost_table(frame), "friction": friction_table(frame),
              "by_origin": by_origin_table(frame)}
    errors: list[str] = []
    sa = tables["split_audit"]
    if sa["group_overlap"]:
        errors.append(f"ERROR: groups appear in both train and test: {sa['group_overlap'][:5]}")
    if sa["test_heldout_overlap"]:
        warns.append(f"Held-out groups also in test (listed, neither is trained on): {sa['test_heldout_overlap']}")
    if sa["heldout_train_overlap"]:
        warns.append(f"Held-out groups also in train (listed, not an error): {sa['heldout_train_overlap']}")

    if feature_fn:
        lrows, tables["leakage"] = leakage_rows(train, scorer, now_fn, feature_fn, frame, scored_items, decisions,
                                                by_id, seed)
        rows += lrows
        for og, t in tables["leakage"].items():
            for task, v in t.items():
                if v.get("warn"):
                    warns.append(f"Leakage ({og}, {task}): {v['message']}")
    else:
        notes.append("Leakage audit not run: no feature extractor.")

    if ablate:
        arows, tables["ablations"], anotes = ablation_rows(train, scored_items, scorer, make_scorer, trainer,
                                                           profiles, cost_fn, train_sources, train_attacks, specs, by_id,
                                                           n_boot, seed, now_fn)
        rows += arows
        notes += anotes
    else:
        notes.append("Ablations not run (--no-ablate).")

    for r in rows:
        if r["id"].startswith("mandate.breaches_allowed") and r["value"]:
            errors.append(f"ERROR: {int(r['value'])} breached payments were allowed or stepped up "
                          f"({r['origin']}). Must be 0.")
        if r["id"].startswith("actor.macro_f1.") and r["id"].count(".") == 2 and r["status"] == "measured" \
                and r["origin"] == "real" and r["groups"] < 20:
            warns.append(f"Real-origin test set has only {r['groups']} groups; intervals are wide.")
    if not (frame.og == "real").any():
        warns.append("No real (volunteer or browser) sessions in the scored splits: the headline is not attempted.")
    return {"generated_at": _now(), "seed": seed, "n_boot": n_boot, "headline_origin": "real",
            "dataset": dataset_counts(records, {"train": len(train), "test": len(test), "heldout": len(held)}),
            "replay_rule": REPLAY_RULE, "metrics": rows, "tables": tables, "notes": notes,
            "errors": errors, "warnings": sorted(set(warns))}


def _now() -> str:
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    t = datetime.fromtimestamp(float(epoch), UTC) if epoch else datetime.now(UTC)
    return t.isoformat(timespec="seconds")


def split_audit(train, test, held, train_sources, train_attacks) -> dict:
    def g(rs):
        return {r.label.group for r in rs}

    return {"group_overlap": sorted(g(train) & g(test)),  # error
            "test_heldout_overlap": sorted(g(test) & g(held)),  # listed openly: neither set is trained on
            "heldout_train_overlap": sorted(g(held) & g(train)),  # listed openly
            "train": len(train), "test": len(test), "heldout": len(held),
            "unseen_sources": sorted({r.label.source for r in held} - train_sources),
            "unseen_attacks": sorted({r.label.attack for r in held if r.label.attack} - train_attacks)}


def cost_table(frame: pd.DataFrame) -> dict:
    out = {}
    for og in ORIGINS:
        t = _test(frame[frame.og == og])
        if t.empty:
            out[og] = None
            continue
        ha = (t.actor_true == "llm_agent") & ~t.fraud_true
        hh = (t.actor_true == "human") & ~t.fraud_true
        pol = {}
        for col, label in POLICIES.items():
            fr = t[t.fraud_true]
            pol[col] = {"label": label, "cost_per_1000": cost_per_1000(t, col), "n": len(t),
                        "fraud_allowed": float((fr[col] == "allow").mean()) if len(fr) else None,
                        "honest_agent_not_allowed": float((t[ha][col] != "allow").mean()) if ha.any() else None,
                        "honest_human_not_allowed": float((t[hh][col] != "allow").mean()) if hh.any() else None}
        w = pol["action"]["cost_per_1000"]
        pol["beats_round1_rule"] = w < pol["round1_rule"]["cost_per_1000"]
        pol["beats_strong_rule"] = w < pol["strong_rule"]["cost_per_1000"]
        out[og] = pol
    return out


def friction_table(frame: pd.DataFrame) -> dict:
    out = {}
    for og in ORIGINS:
        t = _test(frame[frame.og == og])
        res = {}
        for who, mask in (("honest_agent", (t.actor_true == "llm_agent") & ~t.fraud_true),
                          ("honest_human", (t.actor_true == "human") & ~t.fraud_true)):
            sub = t[mask]
            res[who] = {"n": len(sub), **{a: (float((sub.action == a).mean()) if len(sub) else None)
                                          for a in ("allow", "step_up", "hold", "block")}}
        out[og] = res
    return out


def by_origin_table(frame: pd.DataFrame) -> dict:
    from eval import metrics as M
    out = {}
    for o in ("volunteer", "browser", "simulated"):
        d = frame[frame.origin == o]
        t, s = _test(d), _std(d)
        out[o] = {"sessions_scored": len(d), "test_n": len(t), "actor_macro_f1": M.macro_f1(s) if len(s) else None,
                  "fraud_roc_auc": M.roc_auc(t), "cost_per_1000": cost_per_1000(t, "action") if len(t) else None}
    return out


def leakage_rows(train, scorer, now_fn, feature_fn, frame, scored_items, decisions, by_id, seed):
    rows, table = [], {}
    try:
        tr_dec = score_all(scorer, [(None, r) for r in train], now_fn)
        feats = {}
        for r, d in zip(train, tr_dec, strict=True):
            feats[r.session.session_id] = feature_fn(r, d)
        for (_, r), d in zip(scored_items, decisions, strict=True):
            feats[r.session.session_id] = feature_fn(r, d)
    except Exception as e:  # noqa: BLE001 feature code is owned elsewhere; report instead of crashing the run
        bad = {"status": "not attempted", "message": f"feature extraction failed: {e}", "warn": False, "top": []}
        return [], {g: {"actor": bad, "fraud": bad} for g in (*ORIGINS, "pooled")}

    def matrix(ids, which):
        out = []
        for sid in ids:
            beh, rk = feats[sid]
            out.append(dict(beh) if which == "actor" else dict(rk) if which == "fraud" else {**beh, **rk})
        return pd.DataFrame(out)

    tr_ids = [r.session.session_id for r in train]
    tr_actor = pd.Series([r.label.actor for r in train])
    tr_fraud = pd.Series([bool(r.label.fraud) for r in train])
    tr_real = pd.Series([r.label.origin in REAL for r in train])

    def run_one(task, name, sl, full_id, group):
        ids = list(sl.session_id)
        if task == "actor":
            ytr, yte, which = tr_actor, sl.actor_true, "actor"
        elif task == "fraud":
            ytr, yte, which = tr_fraud, sl.fraud_true, "fraud"
        else:
            ytr, yte, which = tr_real, sl.og == "real", "origin"
        if not ids:
            res = {"task": name, "status": "not attempted", "top": [], "warn": False, "message": ""}
        else:
            keep = (tr_actor == task.removeprefix("origin_")) if task.startswith("origin_") else pd.Series(True, index=tr_actor.index)
            keep_ids = [i for i, k in zip(tr_ids, keep, strict=True) if k]
            res = leakage.audit(matrix(keep_ids, which), ytr[keep].reset_index(drop=True), matrix(ids, which),
                                yte.reset_index(drop=True), task="origin" if which == "origin" else task, seed=seed)
            res["task"] = name
        table.setdefault(group, {})[name] = res
        top = res["top"][0] if res.get("top") else None
        metric = "macro-F1" if task == "actor" else "ROC-AUC"
        rows.append({
            "id": f"leakage.{name}.best_single_feature.{group}",
            "name": f"Best single feature, {name.replace('_', ' ')} ({metric})",
            "value": top["score"] if top else None,
            "test_set": f"{group}: test split, n={len(ids)}" + (f"; feature {top['feature']}" if top else ""),
            "baseline": by_id.get(full_id, {}).get("value") if full_id else None, "baseline_name": "full model",
            "status": "measured" if top else "not attempted", "origin": group, "n": len(ids),
            "groups": int(sl.group.nunique()) if len(sl) else 0, "ci95": None})

    for og in ORIGINS:
        dog = frame[frame.og == og]
        run_one("actor", "actor", _std(dog), f"actor.macro_f1.{og}", og)
        run_one("fraud", "fraud", _test(dog), f"fraud.roc_auc.{og}", og)
    run_one("actor", "actor", _std(frame), None, "pooled")
    run_one("origin", "origin", _test(frame), None, "pooled")
    for c in CLASSES:
        sub = _test(frame)
        run_one(f"origin_{c}", f"origin_{c}", sub[sub.actor_true == c], None, "pooled")
    return rows, table


def ablation_rows(train, scored_items, scorer, make_scorer, trainer, profiles, cost_fn, train_sources, train_attacks,
                  specs, by_id, n_boot, seed, now_fn):
    rows, table, notes = [], {}, []
    for name, label in ABLATIONS.items():
        retrained, err = False, None
        with tempfile.TemporaryDirectory() as tmp:
            try:
                retrained = bool(trainer and trainer(train, Path(tmp) / name, name))
            except Exception as e:  # noqa: BLE001
                err = str(e)
            flag = (SCORER_NAME.get(name, name),)
            if retrained:  # same inputs removed at scoring time as in training
                decs = replay_all(make_scorer(Path(tmp) / name), scored_items, now_fn, ablate=flag)
            else:
                decs = replay_all(scorer, scored_items, now_fn, ablate=flag)
        method = "retrained" if retrained else "inference-only"
        if not retrained:
            notes.append(f"Ablation '{name}' is inference-only (switched off at scoring, not retrained)"
                         + (f": retrain failed: {err}" if err else "."))
        fr = build_frame([(s, r, d) for (s, r), d in zip(scored_items, decs, strict=True)], profiles,
                         train_sources, train_attacks, cost_fn)
        table[name] = {"label": label, "method": method}
        for r in metric_rows(fr, specs, n_boot=n_boot, seed=seed, ids=ABLATION_BASES):
            full = by_id.get(r["id"], {})
            base_id, og = r["id"].rsplit(".", 1)
            rows.append({**r, "id": f"ablation.{name}.{base_id}.{og}", "name": f"Without {label}: {r['name']}",
                         "baseline": full.get("value"), "baseline_name": "full model", "method": method})
    return rows, table, notes


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", type=Path, default=ROOT / "data" / "sessions.jsonl")
    ap.add_argument("--models", type=Path, default=ROOT / "models")
    ap.add_argument("--keys", type=Path, default=ROOT / "data" / "keys")
    ap.add_argument("--out", type=Path, default=ROOT / "eval")
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--now-s", type=float, default=None, help="fixed clock for the scorer (default: per session, as in training)")
    ap.add_argument("--no-ablate", action="store_true")
    a = ap.parse_args(argv)
    from eval.render import render
    t0 = time.time()
    records = load_records(a.data)
    parts = default_parts(a.keys, a.seed)
    if a.now_s is not None:
        parts["now_fn"] = lambda r: a.now_s
    res = run_eval(records, model_dir=a.models, n_boot=a.boot, seed=a.seed, ablate=not a.no_ablate, **parts)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "results.json").write_text(json.dumps(res, indent=2, default=str) + "\n")
    (a.out / "RESULTS.md").write_text(render(res))
    print(f"wrote {a.out / 'results.json'} and RESULTS.md in {time.time() - t0:.0f}s; "
          f"{len(res['warnings'])} warnings")
    for w in res["warnings"]:
        print("WARNING:", w)
    for e in res["errors"]:
        print(e)
    if res["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
