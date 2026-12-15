"""Simple baselines on the same split as eval/evaluate.py."""
import warnings, numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.metrics import f1_score, recall_score, roc_auc_score, average_precision_score
from warrant.train import CLASSES, featurize, load_rows, split
warnings.filterwarnings("ignore")

rows = load_rows(); X, meta = featurize(rows); is_train, held = split(meta)
test = ~is_train; X = X.fillna(0)
Xtr, mtr = X[is_train], meta[is_train]; Xte, mte = X[test], meta[test].reset_index(drop=True)
print("train", int(is_train.sum()), "test", int(test.sum()), "cols", len(X.columns))
h = held[test].values
sl = {"Known tools (no held-out)": ~h & (mte.hard_mode.values == 0), "Unseen tool skyvern": (mte.source == "skyvern").values}

# detection baselines
maj = mtr.actor.mode()[0]
lr = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)).fit(Xtr, mtr.actor)
pred = {"Majority class": np.array([maj] * len(mte)), "Logistic regression": lr.predict(Xte)}
print("\nDETECTION  macro-F1 / recall human,bot,agent")
for name, p in pred.items():
    for sname, m in sl.items():
        d = mte[m]
        if len(d) == 0: continue
        f1 = f1_score(d.actor, p[m], labels=[c for c in CLASSES if c in set(d.actor)], average="macro", zero_division=0)
        rec = recall_score(d.actor, p[m], labels=CLASSES, average=None, zero_division=0)
        print(f"{name:22s} {sname:28s} n={len(d):4d} F1={f1:.3f} rec={np.round(rec,2)}")

# fraud baselines
ytr = mtr.fraud
lrf = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced")).fit(Xtr, ytr)
scores = {"Rule score (new payee x amount)": (Xte["new_payee"].values * np.log1p(mte.amount.values)),
          "Logistic regression": lrf.predict_proba(Xte)[:, 1]}
print("\nFRAUD  ROC-AUC / PR-AUC")
fs = {"Seen attacks (test)": ~h, "All non-train": np.ones(len(mte), bool),
      "Unseen slow_drain": ((mte.attack == "slow_drain") | (mte.fraud == 0)).values}
for name, s in scores.items():
    for sname, m in fs.items():
        y = mte.fraud.values[m]
        if len(set(y)) < 2: continue
        print(f"{name:34s} {sname:22s} n={m.sum():4d} ROC={roc_auc_score(y, s[m]):.3f} PR={average_precision_score(y, s[m]):.3f}")
