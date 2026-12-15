"""Step 9 - evaluation harness. Writes eval/results.md."""
import json
import time
import warnings

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import average_precision_score, f1_score, recall_score, roc_auc_score

from warrant.policy import cost, decide
from warrant.scorer import Scorer
from warrant.train import CLASSES, featurize, load_rows, split
from warrant.world import DATA

warnings.filterwarnings("ignore")
NOW = 1.75e9 + 3600
OUT = DATA.parent / "eval" / "results.md"
ABLATIONS = {
    "traps (canary + paired page)": ["canary_hit", "probe_ratio"],
    "mandate check": ["mandate_breach", "mandate_cap_use"],
    "payee fit (intent-fit)": ["intent_llr", "intent_payee", "intent_mcc", "intent_amount"],
    "fingerprint": ["fp_webdriver", "fp_headless_ua", "fp_plugins", "fp_languages",
                    "fp_default_viewport", "fp_tz_utc"],
}


def cost_per_1000(actions, amounts, fraud):
    return 1000 * np.mean([cost(a, A, y) for a, A, y in zip(actions, amounts, fraud)])


def fraud_model(Xtr, y):
    base = lgb.LGBMClassifier(n_estimators=300, learning_rate=0.05, num_leaves=15,
                            min_child_samples=10, verbose=-1)
    return CalibratedClassifierCV(base, method="sigmoid", cv=5).fit(Xtr, y)


def main():
    rows = load_rows()
    X, meta = featurize(rows)
    is_train, held = split(meta)
    test = ~is_train
    sc = Scorer()

    # full pipeline on every non-training session (scorer = what the API returns)
    outs, lat = [], []
    for r, keep in zip(rows, test):
        if not keep:
            continue
        o = sc.score(r, now=NOW)
        outs.append(o)
        lat.append(o["latency_ms"])
    res = pd.DataFrame(outs)
    m = meta[test].reset_index(drop=True)
    res["actor_true"], res["fraud_true"] = m.actor, m.fraud
    res["source"], res["attack"], res["hard"], res["assist"], res["held"] = (
        m.source, m.attack, m.hard_mode, m.assistive, held[test].values)
    res["pred3"] = res["class"].replace({"unknown_automation": "agent"})
    L = []
    w = L.append
    w("# Warrant - evaluation results\n")
    w("Data is the synthetic stand-in set from `warrant/generate.py`; rerun on real sessions for headline numbers.\n")
    w(f"Train {int(is_train.sum())} · test {int((test & ~held).sum())} · held-out {int(held.sum())} "
      "(unseen tool: skyvern, unseen attack: slow_drain). Split grouped by person/script.\n")

    # --- who is acting
    w("## 1 Who is acting\n")
    w("| Slice | n | macro-F1 | recall human | recall bot | recall agent |\n|---|---|---|---|---|---|")

    def actor_row(name, d):
        if len(d) == 0:
            return
        present_labels = [c for c in CLASSES if c in set(d.actor_true)]
        f1 = f1_score(d.actor_true, d.pred3, labels=present_labels, average="macro", zero_division=0)
        rec = recall_score(d.actor_true, d.pred3, labels=CLASSES, average=None, zero_division=0)
        present = set(d.actor_true)
        cells = [f"{r:.2f}" if c in present else "–" for c, r in zip(CLASSES, rec)]
        w(f"| {name} | {len(d)} | {f1:.3f} | " + " | ".join(cells) + " |")

    base = res[~res.held & (res.hard == 0)]
    actor_row("Test (known tools, no hard mode)", base)
    actor_row("Unseen tool: skyvern", res[res.source == "skyvern"])
    for lvl in (1, 2, 3, 4):
        actor_row(f"Hard mode level {lvl}", res[res.hard == lvl])
    actor_row("Assistive-technology users", res[res.assist])
    actor_row("Real browser sessions (bots/collect.py)", res[res.source.str.endswith("-real")])
    w(f"\nSessions flagged `unknown_automation`: {int((res['class'] == 'unknown_automation').sum())}\n")

    # --- fraud
    w("## 2 Fraud\n| Slice | n | fraud | ROC-AUC | PR-AUC |\n|---|---|---|---|---|")
    for name, d in [("Test (seen attacks)", res[~res.held]), ("All non-train incl. held-out", res),
                    ("Unseen attack slow_drain vs. all legit test", res[(res.attack == "slow_drain") | (res.fraud_true == 0)]),
                    ("Unseen tool skyvern", res[res.source == "skyvern"])]:
        if d.fraud_true.nunique() == 2:
            w(f"| {name} | {len(d)} | {int(d.fraud_true.sum())} | {roc_auc_score(d.fraud_true, d.fraud_p):.3f} | "
                f"{average_precision_score(d.fraud_true, d.fraud_p):.3f} |")

    # --- cost
    w("\n## 3 Cost (₹ per 1,000 sessions, lower is better)\n| Policy | ₹ / 1,000 | fraud allowed | honest agents stopped or stepped up |\n|---|---|---|---|")
    newp = X[test]["new_payee"].values == 1
    big = res.amount.values > 5000
    breach = X[test]["mandate_breach"].values == 1
    honest_agent = (res.actor_true == "agent") & (res.fraud_true == 0)
    policies = {
        "Allow all": ["allow"] * len(res),
        "Simple rule (new payee & amount > ₹5,000 → hold)": np.where(newp & big, "hold", "allow"),
        "Block all bots/agents": np.where(res.actor_true != "human", "block", "allow"),
        "**Warrant**": res.action.values,
    }
    for name, acts in policies.items():
        acts = np.asarray(acts)
        c = cost_per_1000(acts, res.amount, res.fraud_true)
        fa = int(((acts == "allow") & (res.fraud_true == 1)).sum())
        friction = float(np.mean(acts[honest_agent] != "allow")) if honest_agent.any() else 0
        w(f"| {name} | {c:,.0f} | {fa} | {friction:.0%} |")
    w(f"\nMandate breaches allowed by Warrant: {int(((res.action == 'allow') & breach).sum())} (must be 0)\n")
    w("Action mix for Warrant: " + ", ".join(f"{k} {v}" for k, v in res.action.value_counts().items()) + "\n")

    # --- speed, explanations
    lat = np.array(lat[5:]) if len(lat) > 10 else np.array(lat)
    w("## 4 Speed and explanations\n")
    w(f"- Scoring latency (this container's CPU): p50 **{np.percentile(lat, 50):.1f} ms**, p95 **{np.percentile(lat, 95):.1f} ms** (target < 100 ms)")
    w(f"- Decisions with at least one reason: **{np.mean(res.reasons.map(len) > 0):.0%}** (target 100%)")
    w(f"- Non-allow decisions with a 'would pass' statement: **{np.mean(res[res.action != 'allow'].would_pass.map(len) > 0):.0%}**\n")

    # --- ablations (retrain the fraud model without each part)
    w("## 5 Ablations (fraud model retrained without the part)\n| Removed | ROC-AUC (all non-train) | PR-AUC | ₹ / 1,000 |\n|---|---|---|---|")
    Xtr, ytr = X[is_train], meta.fraud[is_train]
    for name, drop in [("nothing (full model)", [])] + list(ABLATIONS.items()):
        cols = [c for c in X.columns if c not in drop]
        mdl = fraud_model(Xtr[cols], ytr)
        p = mdl.predict_proba(X[test][cols])[:, 1]
        use_rule = "mandate check" not in name
        acts = [decide(pi, A, mandate_breach=bool(b) and use_rule) for pi, A, b in zip(p, res.amount, breach)]
        w(f"| {name} | {roc_auc_score(res.fraud_true, p):.3f} | {average_precision_score(res.fraud_true, p):.3f} | "
            f"{cost_per_1000(acts, res.amount, res.fraud_true):,.0f} |")
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
