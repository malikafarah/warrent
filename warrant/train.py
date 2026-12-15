"""Step 6 - train the detector (3-class LightGBM + human-only Isolation Forest)
and the calibrated fraud model. Held-out tool (skyvern) and attack (slow_drain)
are never seen in training; the rest is split by person/script group."""
import json
import pickle
import warnings

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import IsolationForest
from sklearn.model_selection import GroupShuffleSplit

from .features import extract
from .intent import IntentFit
from .mandate import MandateChecker
from .schema import Session
from .world import DATA, load_users

warnings.filterwarnings("ignore")
MODELS = DATA.parent / "models"
CLASSES = ["human", "bot", "agent"]
HELD_OUT_SOURCES, HELD_OUT_ATTACKS = {"skyvern"}, {"slow_drain"}


def featurize(rows, users=None, fit=None):
    users = users or load_users()
    fit = fit or IntentFit(users)
    mc = MandateChecker()
    X, meta = [], []
    for r in rows:
        s = Session.model_validate(r)
        X.append(extract(s, mc.check(s, now=1.75e9 + 3600), fit, users))
        lab = r["label"]
        pays = s.payments()
        meta.append({**lab, "session_id": s.session_id, "amount": pays[-1].amount if pays else 0.0})
    return pd.DataFrame(X), pd.DataFrame(meta)


def load_rows():
    """Synthetic stand-in sessions + any real labelled sessions (bots/collect.py, volunteers)."""
    rows = [json.loads(l) for l in open(DATA / "sessions.jsonl")]
    for name in ("real.jsonl", "volunteers.jsonl"):     # volunteers.jsonl: consented human sessions (git-ignored)
        f = DATA / name
        if f.exists():
            rows += [json.loads(l) for l in open(f, encoding="utf-8")]
    return rows


def split(meta, seed=0):
    held = meta.source.isin(HELD_OUT_SOURCES) | meta.attack.isin(HELD_OUT_ATTACKS)
    if "heldout" in meta:                      # real runs flagged as an unseen agent configuration
        held |= meta["heldout"].fillna(False).astype(bool)
    rest = meta[~held]
    gss = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=seed)
    tr_idx, te_idx = next(gss.split(rest, groups=rest.group))
    is_train = pd.Series(False, index=meta.index)
    is_train.iloc[rest.index[tr_idx]] = True
    return is_train, held


def main():
    rows = load_rows()
    X, meta = featurize(rows)
    is_train, held = split(meta)
    Xtr, mtr = X[is_train], meta[is_train]
    y_actor = mtr.actor.map({c: i for i, c in enumerate(CLASSES)})

    detector = lgb.LGBMClassifier(objective="multiclass", n_estimators=250, learning_rate=0.05,
                                  num_leaves=15, min_child_samples=10, verbose=-1, n_jobs=1)
    detector.fit(Xtr, y_actor)

    novelty = IsolationForest(n_estimators=60, contamination=0.02, random_state=0)
    novelty.fit(Xtr[mtr.actor == "human"])

    base = lgb.LGBMClassifier(n_estimators=300, learning_rate=0.05, num_leaves=15,
                              min_child_samples=10, verbose=-1, n_jobs=1)
    fraud = CalibratedClassifierCV(base, method="sigmoid", cv=3)
    fraud.fit(Xtr, mtr.fraud)
    # an uncalibrated twin used only for fast SHAP explanations
    explainer_model = lgb.LGBMClassifier(n_estimators=300, learning_rate=0.05, num_leaves=15,
                                         min_child_samples=10, verbose=-1, n_jobs=1).fit(Xtr, mtr.fraud)

    MODELS.mkdir(exist_ok=True)
    pickle.dump({"columns": list(X.columns), "detector": detector, "novelty": novelty,
                 "fraud": fraud, "explainer_model": explainer_model, "classes": CLASSES},
                open(MODELS / "warrant.pkl", "wb"))
    split_df = meta[["session_id"]].assign(split=np.where(is_train, "train", np.where(held, "held_out", "test")))
    split_df.to_csv(DATA / "split.csv", index=False)
    print(f"trained on {is_train.sum()} sessions; test {(~is_train & ~held).sum()}; held-out {held.sum()}")


if __name__ == "__main__":
    main()
