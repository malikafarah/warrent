"""Leakage audit: how well does the single best feature do alone? A near-perfect one means the task is too easy."""
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, roc_auc_score
from sklearn.tree import DecisionTreeClassifier

from eval.metrics import CLASSES

ACTOR_WARN = 0.90  # macro-F1 from one feature
FRAUD_WARN = 0.95  # ROC-AUC from one feature


def audit(train_x: pd.DataFrame, train_y: pd.Series, test_x: pd.DataFrame, test_y: pd.Series, *, task: str,
          seed: int, top: int = 5) -> dict:
    """Fit a depth-3 tree on one feature at a time (train only) and score it on the test slice."""
    out = []
    cols = [c for c in train_x.columns if c in test_x.columns]
    present = [c for c in CLASSES if (test_y == c).any()] if task == "actor" else None
    if test_y.nunique() < 2 or train_y.nunique() < 2 or len(train_x) == 0:
        return {"task": task, "status": "not attempted", "top": [], "warn": False}
    for c in cols:
        tr, te = train_x[[c]].fillna(0.0).to_numpy(), test_x[[c]].fillna(0.0).to_numpy()
        if np.ptp(tr) == 0:
            continue
        tree = DecisionTreeClassifier(max_depth=3, random_state=seed).fit(tr, train_y)
        if task == "actor":
            score = f1_score(test_y, tree.predict(te), labels=present, average="macro", zero_division=0)
        else:
            classes = list(tree.classes_)
            if True not in classes:
                continue
            score = roc_auc_score(test_y.astype(int), tree.predict_proba(te)[:, classes.index(True)])
        out.append((c, float(score)))
    out.sort(key=lambda t: -t[1])
    limit = ACTOR_WARN if task == "actor" else FRAUD_WARN
    warn = bool(out) and out[0][1] >= limit
    what = ("tells simulated sessions from real ones" if task.startswith("origin") else
            "nearly solves the task")
    return {"task": task, "status": "measured" if out else "not attempted", "metric":
            "macro-F1" if task == "actor" else "ROC-AUC", "threshold": limit, "warn": warn,
            "top": [{"feature": f, "score": s} for f, s in out[:top]],
            "message": (f"WARNING: '{out[0][0]}' alone scores {out[0][1]:.3f} and {what}; check the data "
                        "generator.") if warn else ""}
