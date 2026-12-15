"""The metric list: which slice, which function, which baseline. One spec becomes one row per origin group."""
from collections.abc import Callable
from dataclasses import dataclass

import pandas as pd

from eval import metrics as M

Slice = Callable[[pd.DataFrame], pd.DataFrame]
BUDGET_MS = 100.0


def _test(d): return d[d.split == "test"]
def _std(d): return d[(d.split == "test") & (d.hard_mode == 0)]
def _hard(level): return lambda d: d[(d.split == "test") & (d.hard_mode == level)]
def _hard_any(d): return d[(d.split == "test") & (d.hard_mode > 0)]
def _assistive(d): return d[(d.split == "test") & d.assistive]
def _held(d): return d[d.split == "heldout"]
def _all(d): return d


def _unseen_model(d): return d[(d.split == "heldout") & d.unseen_model]


def _unseen_model_actor(d):
    """Sessions of the unseen agent model plus the test humans and bots, so every class is present."""
    unseen = _unseen_model(d)
    if unseen.empty:
        return unseen
    return pd.concat([unseen, _std(d)[_std(d).actor_true != "llm_agent"]])


def _with_both_classes(d, unseen):
    """Unseen sessions; if they lack fraud or legitimate ones, add those from the test split."""
    if unseen.empty:
        return unseen
    parts = [unseen]
    for flag in (True, False):
        if not (unseen.fraud_true == flag).any():
            parts.append(_test(d)[_test(d).fraud_true == flag])
    return pd.concat(parts)


def _unseen_model_fraud(d): return _with_both_classes(d, _unseen_model(d))
def _unseen_attack_fraud(d):
    """Unseen attacks that succeeded, against every legitimate test session. Attempts that paid nobody are left
    out: a few of them would otherwise stand in for the whole legitimate class."""
    hit = d[(d.split == "heldout") & d.unseen_attack & d.fraud_true]
    return hit if hit.empty else pd.concat([hit, _test(d)[~_test(d).fraud_true]])


@dataclass
class Spec:
    id: str
    name: str
    slice: Slice
    desc: str
    fn: Callable[[pd.DataFrame], float | None]
    baseline: Callable[[pd.DataFrame, pd.DataFrame], float | None] | None = None
    baseline_name: str = ""
    ci: bool = True


def _honest_agents(d): return _test(d)[(_test(d).actor_true == "llm_agent") & ~_test(d).fraud_true]
def _honest_humans(d): return _test(d)[(_test(d).actor_true == "human") & ~_test(d).fraud_true]


def build_specs() -> list[Spec]:
    S: list[Spec] = []
    rule_f1 = lambda d, _: M.macro_f1(d, "actor_rule")
    S.append(Spec("actor.macro_f1", "Actor macro-F1 (no hard mode)", _std, "test split, hard mode 0",
                  M.macro_f1, rule_f1, "webdriver/headless rule"))
    for c in M.CLASSES:
        S.append(Spec(f"actor.recall.{c}", f"Actor recall, {c}", _std, "test split, hard mode 0",
                      lambda d, c=c: M.recall(d, c), lambda d, _, c=c: M.recall(d, c, "actor_rule"),
                      "webdriver/headless rule"))
    for lvl in (1, 2, 3, 4):
        S.append(Spec(f"actor.macro_f1.hard{lvl}", f"Actor macro-F1, hard mode level {lvl}", _hard(lvl),
                      f"test split, hard mode {lvl}", M.macro_f1, rule_f1, "webdriver/headless rule"))
    for lvl in (1, 2, 3, 4):
        for c in ("scripted_bot", "llm_agent"):
            S.append(Spec(f"actor.recall.{c}.hard{lvl}", f"Recall {c}, hard mode level {lvl}", _hard(lvl),
                          f"test split, hard mode {lvl}", lambda d, c=c: M.recall(d, c),
                          lambda d, _, c=c: M.recall(d, c, "actor_rule"), "webdriver/headless rule"))
    S.append(Spec("actor.recall.agent.hard_any", "LLM-agent recall, any hard mode", _hard_any,
                  "test split, hard mode 1 to 4", lambda d: M.recall(d, "llm_agent"),
                  lambda d, _: M.recall(d, "llm_agent", "actor_rule"), "webdriver/headless rule"))
    S.append(Spec("actor.macro_f1.heldout_model", "Actor macro-F1 with the unseen agent model",
                  _unseen_model_actor, "unseen agent model + test humans and bots", M.macro_f1, rule_f1,
                  "webdriver/headless rule"))
    S.append(Spec("actor.recall.agent.heldout_model", "LLM-agent recall, unseen agent model", _unseen_model,
                  "held-out split, agent model not in training", lambda d: M.recall(d, "llm_agent"),
                  lambda d, _: M.recall(d, "llm_agent", "actor_rule"), "webdriver/headless rule"))
    S.append(Spec("actor.recall.human.assistive", "Human recall, assistive-technology users", _assistive,
                  "test split, assistive users", lambda d: M.recall(d, "human"),
                  lambda d, _: M.recall(d, "human", "actor_rule"), "webdriver/headless rule"))
    S.append(Spec("friction.assistive_human.not_allowed", "Honest assistive users not allowed", _assistive,
                  "test split, assistive users, honest",
                  _not_allowed_honest_human,
                  lambda d, full: _not_allowed_non_assistive(full), "same share, non-assistive honest humans"))

    for what, sl, desc in (("test", _test, "test split"),
                           ("heldout_model", _unseen_model_fraud, "unseen agent model (+ test class fill)"),
                           ("heldout_attack", _unseen_attack_fraud, "unseen attack (+ test legitimate)")):
        tag = "" if what == "test" else f".{what}"
        S.append(Spec(f"fraud.roc_auc{tag}", f"Fraud ROC-AUC{'' if what == 'test' else ', ' + what}", sl, desc,
                      M.roc_auc, lambda d, _: M.roc_auc(d, "rule_score"), "strong simple rule"))
        S.append(Spec(f"fraud.pr_auc{tag}", f"Fraud PR-AUC{'' if what == 'test' else ', ' + what}", sl, desc,
                      M.pr_auc, lambda d, _: M.pr_auc(d, "rule_score"), "strong simple rule"))

    for what, sl, desc in (("test", _test, "test split"),
                           ("heldout_model", _unseen_model_fraud, "unseen agent model (+ test class fill)"),
                           ("heldout_attack", _unseen_attack_fraud, "unseen attack (+ test legitimate)")):
        tag = "" if what == "test" else f".{what}"
        nb = _without("payee_breach", sl)
        for m, fn in (("roc_auc", M.roc_auc), ("pr_auc", M.pr_auc)):
            S.append(Spec(f"fraud.{m}.no_payee_breach{tag}", f"Fraud {m.upper().replace('_', '-')}, no payee breach"
                          f"{'' if what == 'test' else ', ' + what}", nb, desc + ", sessions without a payee breach",
                          fn, lambda d, _, m=m: getattr(M, m)(d, "rule_score"), "strong simple rule"))
    nb_all = _without("mandate_breach", _test)
    for m, fn in (("roc_auc", M.roc_auc), ("pr_auc", M.pr_auc)):
        S.append(Spec(f"fraud.{m}.no_mandate_breach", f"Fraud {m.upper().replace('_', '-')}, no mandate breach at all",
                      nb_all, "test split, sessions with no breach or invalid mandate", fn,
                      lambda d, _, m=m: getattr(M, m)(d, "rule_score"), "strong simple rule"))

    cost = lambda col: (lambda d: M.cost_per_1000(d, col))
    cb = lambda col: (lambda d, _: M.cost_per_1000(d, col))
    S.append(Spec("cost.per_1000", "Cost per 1,000 sessions (Rs)", _test, "test split", cost("action"),
                  cb("allow_all"), "allow-all"))
    S.append(Spec("cost.per_1000.vs_round1_rule", "Cost per 1,000 sessions (Rs), vs Round 1 rule", _test,
                  "test split", cost("action"), cb("round1_rule"), "Round 1 rule (new payee, over Rs 5,000: hold)"))
    S.append(Spec("cost.per_1000.vs_strong_rule", "Cost per 1,000 sessions (Rs), vs strong rule", _test,
                  "test split", cost("action"), cb("strong_rule"), "strong rule (breach or unlisted new payee: block)"))
    S.append(Spec("cost.per_1000.heldout", "Cost per 1,000 sessions (Rs), held-out split", _held, "held-out split",
                  cost("action"), cb("strong_rule"), "strong rule"))

    for who, sl, base in (("honest_agent", _honest_agents, lambda a: 1.0 if a == "block" else 0.0),
                          ("honest_human", _honest_humans, lambda a: 1.0 if a == "allow" else 0.0)):
        for a in M.ACTIONS:
            S.append(Spec(f"friction.{who}.{a}", f"Share of {who.replace('_', ' ')}s: {a}", sl,
                          f"test split, {who.replace('_', ' ')}s",
                          lambda d, a=a: float((d.action == a).mean()),
                          lambda d, _, a=a, base=base: base(a) if len(d) else None,
                          "block all non-humans" if who == "honest_agent" else "allow-all"))

    S.append(Spec("latency.p50_ms", "Scoring latency p50 (ms)", _all, "all scored sessions",
                  lambda d: M.percentile(d, 50), lambda d, _: BUDGET_MS, "100 ms budget", ci=False))
    S.append(Spec("latency.p95_ms", "Scoring latency p95 (ms)", _all, "all scored sessions",
                  lambda d: M.percentile(d, 95), lambda d, _: BUDGET_MS, "100 ms budget", ci=False))
    S.append(Spec("reasons.share", "Share of decisions with reason codes", _all, "all scored sessions",
                  lambda d: float((d.n_reasons >= 1).mean()) if len(d) else None, lambda d, _: 1.0,
                  "target 100%", ci=False))
    S.append(Spec("mandate.breaches_allowed", "Breached payments allowed or stepped up", _all,
                  "all scored sessions", lambda d: float(d.leaks.sum()) if len(d) else None,
                  lambda d, _: float(d.breach_payments_all.sum()),
                  "allow-all (every breach goes through)", ci=False))
    return S


def _without(col: str, sl: Slice) -> Slice:
    def inner(d):
        x = sl(d)
        return x[~x[col]]
    return inner


def _not_allowed_honest_human(d: pd.DataFrame) -> float | None:
    d = d[(~d.fraud_true) & (d.actor_true == "human")]
    return None if d.empty else float((d.action != "allow").mean())


def _not_allowed_non_assistive(full: pd.DataFrame) -> float | None:
    t = _test(full)
    return _not_allowed_honest_human(t[~t.assistive])


ABLATION_BASES = ("actor.macro_f1", "fraud.roc_auc", "cost.per_1000")
