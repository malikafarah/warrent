"""Train the actor model, the human-only novelty model and the calibrated fraud model.

    python -m warrant.train --data data/sessions.jsonl --out models --keys data/keys

Records flagged heldout are never trained on. Test groups are held back by label.group. Fraud folds are grouped too.
"""
import argparse
import json
import pickle
import time
from pathlib import Path

import jwt
import lightgbm as lgb
import numpy as np
from scipy.optimize import minimize
from sklearn.ensemble import IsolationForest
from sklearn.model_selection import StratifiedGroupKFold

from .contract import Profile, Record
from .features import FRAUD_BEHAVIOUR, behaviour, risk
from .intent import IntentFit
from .mandate import KeyStore, MemoryLedger, check
from .world import load_profiles

ACTOR_EXCLUDE = ("coached_pause",)  # fraud-only: depends on the payment moment
CLASSES = ("human", "scripted_bot", "llm_agent")
TEST_FRAC = 0.25
ACTOR = {"objective": "multiclass", "num_class": 3, "learning_rate": 0.05, "num_leaves": 15,
         "min_data_in_leaf": 5, "feature_fraction": 0.5, "bagging_fraction": 0.8, "bagging_freq": 1,
         "lambda_l2": 1.0, "num_threads": 1, "verbose": -1}
FRAUD = {"objective": "binary", "learning_rate": 0.05, "num_leaves": 15, "min_data_in_leaf": 5,
         "feature_fraction": 0.7, "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 1.0,
         "num_threads": 1, "verbose": -1}


def split(records: list[Record], test_frac: float = TEST_FRAC, seed: int = 0):
    """(train, test, heldout). Records flagged heldout are never trained on.

    The rest is divided by label.group within each actor class, so no person or script is in both train and
    test, and every class with two or more groups is tested.
    """
    rest = [r for r in records if not r.label.heldout]
    rng = np.random.default_rng(seed)
    test_groups: set[str] = set()
    for actor in CLASSES:
        groups = sorted({r.label.group for r in rest if r.label.actor == actor})
        if len(groups) > 1:
            n = min(len(groups) - 1, max(1, round(test_frac * len(groups))))
            test_groups |= {groups[k] for k in rng.permutation(len(groups))[:n]}
    train = [r for r in rest if r.label.group not in test_groups]
    test = [r for r in rest if r.label.group in test_groups]
    return train, test, [r for r in records if r.label.heldout]


def mandate_now(r: Record) -> float:
    """Epoch seconds when the session ran: its timestamps if epoch, else just after the mandate was issued."""
    ts = r.session.events[0].ts
    if ts > 1e11:
        return ts / 1000.0
    try:
        return float(jwt.decode(r.session.mandate or "", options={"verify_signature": False})["iat"]) + 1
    except jwt.PyJWTError:
        return time.time()


def featurize(records: list[Record], profiles, keys: KeyStore):
    fit = IntentFit(profiles)
    beh, rsk = [], []
    for r in records:
        s = r.session
        m = check(s, keys, MemoryLedger(), mandate_now(r))
        profile = profiles.get(s.user_id)
        if profile is None:
            profile = Profile(user_id=s.user_id, payees={}, history=[])
        b = behaviour(s)
        beh.append(b)
        rsk.append({**risk(s, profile, m, fit), **{k: b[k] for k in FRAUD_BEHAVIOUR}})
    return beh, rsk


def _matrix(rows: list[dict], cols: list[str]) -> np.ndarray:
    return np.array([[row[c] for c in cols] for row in rows], dtype=float)


def _folds(y: np.ndarray, groups: np.ndarray, seed: int):
    k = max(2, min(3, len(set(groups)), int(y.sum()), int((1 - y).sum())))
    return list(StratifiedGroupKFold(n_splits=k, shuffle=True, random_state=seed).split(y, y, groups))


def _platt(margin: np.ndarray, y: np.ndarray) -> list[float]:
    """Sigmoid calibration p = 1 / (1 + exp(-(a * margin + b))) by maximum likelihood."""
    def nll(w):
        z = w[0] * margin + w[1]
        return float(np.sum(np.logaddexp(0, z) - y * z)) + 1e-3 * float(w[0] ** 2)
    a, b = minimize(nll, [1.0, 0.0], method="BFGS").x
    return [float(a), float(b)]


def fit(records: list[Record], profiles, keys: KeyStore, seed: int = 0) -> dict:
    if not records:
        raise ValueError("no training records")
    beh, rsk = featurize(records, profiles, keys)
    cols_b, cols_f = [c for c in beh[0] if c not in ACTOR_EXCLUDE], list(rsk[0])
    xb, xf = _matrix(beh, cols_b), _matrix(rsk, cols_f)
    y_actor = np.array([CLASSES.index(r.label.actor) for r in records])
    y = np.array([int(r.label.fraud) for r in records])
    groups = np.array([r.label.group for r in records])
    if y.min() == y.max():
        raise ValueError("the fraud model needs both fraud and non-fraud training sessions")
    actor = lgb.train({**ACTOR, "seed": seed}, lgb.Dataset(xb, y_actor, feature_name=cols_b), 200)
    human = xb[y_actor == 0]
    novelty = (IsolationForest(n_estimators=50, contamination=0.02, random_state=seed, n_jobs=1).fit(human)
               if len(human) >= 10 else None)
    oof = np.zeros(len(y))
    members = []
    for i, (tr, va) in enumerate(_folds(y, groups, seed)):
        m = lgb.train({**FRAUD, "seed": seed + i}, lgb.Dataset(xf[tr], y[tr], feature_name=cols_f), 150)
        oof[va] = m.predict(xf[va], raw_score=True)
        members.append(m)
    platt = _platt(oof, y)
    return {"actor": actor, "novelty": novelty, "fraud": members, "cols_b": cols_b, "cols_f": cols_f,
            "platt": platt}


def save(bundle: dict, out, manifest: dict) -> None:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    bundle["actor"].save_model(str(out / "actor.txt"))
    for i, m in enumerate(bundle["fraud"]):
        m.save_model(str(out / f"fraud_{i}.txt"))
    if bundle["novelty"] is not None:
        (out / "novelty.pkl").write_bytes(pickle.dumps(bundle["novelty"]))
    meta = {"classes": list(CLASSES), "behaviour_columns": bundle["cols_b"], "fraud_columns": bundle["cols_f"],
            "platt": bundle["platt"], "n_fraud_models": len(bundle["fraud"]), **manifest}
    (out / "meta.json").write_text(json.dumps(meta, indent=1))


def load_records(path) -> list[Record]:
    with open(path, encoding="utf-8") as fh:
        return [Record.model_validate_json(line) for line in fh if line.strip()]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/sessions.jsonl")
    ap.add_argument("--out", default="models")
    ap.add_argument("--keys", default="data/keys", help="directory of customer keys that signed the mandates")
    a = ap.parse_args(argv)
    train, test, heldout = split(load_records(a.data))
    bundle = fit(train, load_profiles(), KeyStore(a.keys))
    counts = {"train": len(train), "test": len(test), "heldout": len(heldout)}
    save(bundle, a.out, {"counts": counts})
    out = Path(a.out)
    (out / "split.json").write_text(json.dumps(
        {k: [r.session.session_id for r in v] for k, v in (("train", train), ("test", test), ("heldout", heldout))}))
    print(f"trained on {counts['train']} sessions; test {counts['test']}; heldout (not used) {counts['heldout']}")


if __name__ == "__main__":
    main()
