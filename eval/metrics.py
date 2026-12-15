"""Metric functions and the group bootstrap. Every metric takes a frame slice and returns a float or None."""
import zlib
from collections.abc import Callable

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score

CLASSES = ("human", "scripted_bot", "llm_agent")
ACTIONS = ("allow", "step_up", "hold", "block")


def macro_f1(d: pd.DataFrame, pred: str = "actor_pred") -> float | None:
    """Macro-F1 over the classes that occur in the true labels of the slice."""
    if d.empty:
        return None
    present = [c for c in CLASSES if (d.actor_true == c).any()]
    return float(f1_score(d.actor_true, d[pred], labels=present, average="macro", zero_division=0))


def recall(d: pd.DataFrame, cls: str, pred: str = "actor_pred") -> float | None:
    sub = d[d.actor_true == cls]
    return None if sub.empty else float((sub[pred] == cls).mean())


def _two_classes(d: pd.DataFrame) -> bool:
    return len(d) > 0 and d.fraud_true.nunique() == 2


def roc_auc(d: pd.DataFrame, score: str = "fraud_p") -> float | None:
    return float(roc_auc_score(d.fraud_true.astype(int), d[score])) if _two_classes(d) else None


def pr_auc(d: pd.DataFrame, score: str = "fraud_p") -> float | None:
    return float(average_precision_score(d.fraud_true.astype(int), d[score])) if _two_classes(d) else None


def cost_per_1000(d: pd.DataFrame, action: str, cost_fn: Callable[[str, float, bool], float]) -> float | None:
    if d.empty:
        return None
    return float(1000 * np.mean([cost_fn(a, amt, bool(f)) for a, amt, f in zip(d[action], d.amount, d.fraud_true)]))


def share(d: pd.DataFrame, mask: pd.Series, action: str, col: str = "action") -> float | None:
    sub = d[mask]
    return None if sub.empty else float((sub[col] == action).mean())


def percentile(d: pd.DataFrame, q: float) -> float | None:
    return None if d.empty else float(np.percentile(d.latency_ms, q))


def bootstrap_ci(d: pd.DataFrame, fn: Callable[[pd.DataFrame], float | None], key: str, *,
                 n_boot: int, seed: int) -> tuple[float, float] | None:
    """95% interval from resampling whole groups (person or script configuration) with replacement."""
    if n_boot <= 0 or d.empty:
        return None
    d = d.reset_index(drop=True)
    members = [np.asarray(ix) for ix in d.groupby("group", sort=True).indices.values()]
    if len(members) < 2:
        return None
    rng = np.random.default_rng([seed, zlib.crc32(key.encode())])
    vals = []
    for _ in range(n_boot):
        pick = rng.integers(0, len(members), len(members))
        v = fn(d.iloc[np.concatenate([members[i] for i in pick])])
        if v is not None and not np.isnan(v):
            vals.append(v)
    if len(vals) < min(20, n_boot // 2):
        return None
    lo, hi = np.percentile(vals, [2.5, 97.5])
    return float(lo), float(hi)
