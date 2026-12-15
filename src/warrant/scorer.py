"""The scoring path: session -> mandate check -> features -> actor, novelty, fraud -> policy -> Decision.

No side effects: nothing is written and the ledger is only read. Reasons are built from values in this
session, so each one is true for it. Components are fraud-model contributions (log-odds, positive adds risk).
"""
import json
import math
import pickle
import time
from collections.abc import Callable
from pathlib import Path

import lightgbm as lgb
import numpy as np

from .contract import ACTIONS, Decision, MandateResult, Profile, Reason, Session
from .features import COMPONENTS, FRAUD_BEHAVIOUR, behaviour, component, risk
from .intent import IntentFit
from .mandate import KeyStore, Ledger, check
from .policy import decide, max_amount, thresholds

SHAP_MIN = 0.25
# Trust is 100(1 - p), capped when a hard rule applies, so a broken mandate never looks trustworthy.
TRUST_CAP = {"breach": 20, "hold": 40, "step_up": 70}
KNOWN_CONF = 0.7
SHAP_MAX_REASONS = 4
Ctx = dict[str, float]


def _x(v: float) -> str:
    return f"{math.exp(v):.1f}"


def _rule(code: str, text: Callable[[Ctx], str], when: Callable[[Ctx], bool]):
    return code, text, when


EXPLAIN: dict[str, tuple[str, Callable[[Ctx], str], Callable[[Ctx], bool]]] = {
    "new_unlisted_share": _rule("R15", lambda c: "The payee is new to this customer and not covered by a mandate",
                                lambda c: c["new_unlisted_share"] > 0),
    "new_listed_share": _rule("R16", lambda c: "The payee is new to this customer (the mandate does list it)",
                              lambda c: c["new_listed_share"] > 0),
    "new_payee_share": _rule("R15", lambda c: "The payee is new to this customer",
                             lambda c: c["new_payee_share"] > 0 and c["mandate_present"] == 0),
    "new_mcc_share": _rule("R15", lambda c: "The merchant category is new to this customer",
                           lambda c: c["new_mcc_share"] > 0),
    "max_vs_median": _rule("R17", lambda c: f"The largest payment is about {_x(c['max_vs_median'])} times this "
                           "customer's usual payment", lambda c: c["max_vs_median"] > math.log(1.5)),
    "total_log": _rule("R17", lambda c: f"The session pays ₹{c['_total']:,.0f} in total",
                       lambda c: c["_total"] > 0),
    "max_log": _rule("R17", lambda c: f"The session pays ₹{c['_total']:,.0f} in total",
                     lambda c: c["_total"] > 0),
    "n_payments_log": _rule("R19", lambda c: f"{c['_n']:.0f} payments in one session", lambda c: c["_n"] >= 2),
    "tiny_share": _rule("R19", lambda c: "Several very small payments, a pattern used to test stolen cards",
                        lambda c: c["tiny_share"] > 0 and c["_n"] >= 2),
    "pay_gap_min_log": _rule("R19", lambda c: "Payments were made seconds apart",
                             lambda c: 0 <= c["pay_gap_min_log"] < math.log1p(10)),
    "mandate_present": _rule("R21", lambda c: "No mandate was presented", lambda c: c["mandate_present"] == 0),
    "canary_hit": _rule("R11", lambda c: "It followed a hidden instruction that only an AI reading the page code "
                        "would see", lambda c: c["canary_hit"] > 0),
    "probe_ratio": _rule("R12", lambda c: "It slowed down on the page with extra hidden text, as an AI agent "
                         "reading the page would", lambda c: c["probe_ratio"] > 1.5),
    "coached_pause": _rule("R22", lambda c: f"A pause of about {math.expm1(c['coached_pause']):.0f} s between actions "
                           "came before the payment, as in a coached session", lambda c: c["coached_pause"] > math.log1p(20)),
}


def _intent_payee(c: Ctx):
    if c["intent_unnamed_share"] > 0:
        return "R18", "A payee is not one of the payees named in the request"
    if c["intent_payee_min"] < -1 and c["new_payee_share"] > 0:
        return "R15", "The payee is new for this customer"
    if c["intent_payee_min"] < -1:
        return "R15", "The payee is rarely paid by this customer"
    return None


def _intent_mcc(c: Ctx):
    return ("R25", "The merchant category does not match the request") if c["intent_mcc_min"] < -1 else None


def _intent_amount(c: Ctx):
    if c["intent_over_stated"]:
        return "R26", "The amount is more than the amount stated in the request"
    return ("R26", "The amount is unusual for this kind of payment") if c["intent_amount_min"] < -1 else None


DYNAMIC = {"intent_payee_min": _intent_payee, "intent_mcc_min": _intent_mcc, "intent_amount_min": _intent_amount,
           "intent_unnamed_share": _intent_payee, "intent_over_stated": _intent_amount}


def _explain(name: str, ctx: Ctx) -> tuple[str, str] | None:
    if name in DYNAMIC:
        return DYNAMIC[name](ctx)
    rule = EXPLAIN.get(name)
    return (rule[0], rule[1](ctx)) if rule and rule[2](ctx) else None


def _sigmoid(z: float) -> float:
    return 1 / (1 + math.exp(-z))


class Scorer:
    def __init__(self, model_dir, profiles: dict[str, Profile], keys: KeyStore, ledger: Ledger):
        d = Path(model_dir)
        meta = json.loads((d / "meta.json").read_text())
        self.classes = meta["classes"]
        self.cols_b, self.cols_f = meta["behaviour_columns"], meta["fraud_columns"]
        self.slope, self.bias = meta["platt"]
        self.actor = lgb.Booster(model_file=str(d / "actor.txt"))
        self.fraud = [lgb.Booster(model_file=str(d / f"fraud_{i}.txt")) for i in range(meta["n_fraud_models"])]
        nov = d / "novelty.pkl"
        self.novelty = pickle.loads(nov.read_bytes()) if nov.is_file() else None
        self.profiles, self.keys, self.ledger = profiles, keys, ledger
        self.fit = IntentFit(profiles)
        self._warm()

    def _warm(self) -> None:
        xb, xf = np.zeros((1, len(self.cols_b))), np.zeros((1, len(self.cols_f)))
        for _ in range(2):
            self.actor.predict(xb, num_threads=1)
            if self.novelty is not None:
                self.novelty.predict(xb)
            for m in self.fraud:
                m.predict(xf, pred_contrib=True, num_threads=1)

    def score(self, session: Session, now_s: float | None = None, *, ablate: tuple[str, ...] = ()) -> Decision:
        t0 = time.perf_counter()
        now_s = time.time() if now_s is None else now_s
        mandate = MandateResult() if "mandate" in ablate else check(session, self.keys, self.ledger, now_s)
        profile = self.profiles.get(session.user_id) or Profile(user_id=session.user_id, payees={}, history=[])
        b = behaviour(session)
        r = risk(session, profile, mandate, None if "intent" in ablate else self.fit)
        if "fingerprint" in ablate:
            b = {k: (-1.0 if k.startswith("fp_") else v) for k, v in b.items()}
        if "traps" in ablate:
            b["canary_hit"], b["probe_ratio"] = 0.0, -1.0
        feats = {**r, **{k: b[k] for k in FRAUD_BEHAVIOUR}}

        xb = np.array([[b[c] for c in self.cols_b]])
        probs = self.actor.predict(xb, num_threads=1)[0]
        actor = self.classes[int(np.argmax(probs))]
        unknown = bool(self.novelty is not None and self.novelty.predict(xb)[0] == -1 and probs[0] < 0.5
                       and probs.max() < KNOWN_CONF)

        xf = np.array([[feats[c] for c in self.cols_f]])
        margin = float(np.mean([m.predict(xf, raw_score=True, num_threads=1)[0] for m in self.fraud]))
        contrib = np.mean([m.predict(xf, pred_contrib=True, num_threads=1)[0][:-1] for m in self.fraud], axis=0)
        p = _sigmoid(self.slope * margin + self.bias)
        comps = dict.fromkeys(COMPONENTS, 0.0)
        for name, c in zip(self.cols_f, contrib):
            comps[component(name)] += float(c) * self.slope

        pays = session.payments()
        total = float(sum(p_.amount or 0.0 for p_ in pays))
        sig = session.signature
        declared = sig.verified or mandate.status in ("ok", "breach")
        p_human = float(probs[0])
        reasons = list(mandate.violations)
        would_pass = list(mandate.would_pass)
        floors: list[str] = []
        if sig.present and not sig.verified:
            reasons.append(Reason(code="R03", text="The request signature did not verify", weight=5.0))
            would_pass.append("the request signature verifies against the agent's published key")
            floors.append("step_up")
        if declared and p_human > 0.5:
            reasons.append(Reason(code="R20", weight=4.0, text="It declares itself an agent (signature or mandate) "
                                  f"but moves like a person ({p_human:.0%} human-like)"))
            would_pass.append("the session shows the agent's own interaction, not imitated human input")
            floors.append("step_up")
        elif not declared and p_human < 0.4 and mandate.status != "invalid":
            kind = "an AI agent" if actor == "llm_agent" else "a script"
            reasons.append(Reason(code="R21", weight=3.0, text=f"It behaves like {kind} but carries no valid "
                                  "mandate or verified signature"))
            would_pass.append("the agent presents a valid mandate or a verified signature")
            floors.append("step_up")
        if unknown:
            reasons.append(Reason(code="R23", weight=3.0, text="Automation unlike any human or known agent seen in training"))
            if mandate.status != "ok":
                floors.append("step_up")
        if (not declared and (p_human < 0.4 or unknown) and feats["new_payee_share"] > 0
                and mandate.status != "invalid"):
            reasons.append(Reason(code="R24", weight=4.0, text="Automation with no valid mandate or verified "
                                  "signature is paying a payee new to this customer"))
            would_pass.append("a valid mandate or verified signature covers the payment, or the payee is one "
                              "this customer has paid before")
            floors.append("hold")
        ctx: Ctx = {**feats, "_total": total, "_n": float(len(pays))}
        shap = 0
        for i in np.argsort(-contrib):
            name = self.cols_f[i]
            if contrib[i] * self.slope <= SHAP_MIN or shap >= SHAP_MAX_REASONS:
                break
            hit = _explain(name, ctx)
            if hit and not any(x.code == hit[0] for x in reasons):
                reasons.append(Reason(code=hit[0], text=hit[1], weight=round(float(contrib[i]) * self.slope, 3)))
                shap += 1

        breach = mandate.status in ("breach", "invalid")
        action = decide(p, total, breach=breach)
        if pays:
            for f in floors:
                if ACTIONS.index(action) < ACTIONS.index(f):
                    action = f
        caps = [TRUST_CAP[f] for f in floors] + ([TRUST_CAP["breach"]] if breach else [])
        policy_action = decide(p, total)
        th = thresholds(total)
        if policy_action != "allow":
            reasons.append(Reason(code="R30", weight=round(p, 3), text=f"Estimated fraud risk of {p:.1%} is above the "
                                  f"{th['allow']:.2%} limit for allowing a total of ₹{total:,.0f}"))
            lim = max_amount("allow", p)
            would_pass.append(f"the total is ₹{lim:,.0f} or less" if lim >= 1 else
                              "the payee is confirmed with the customer through a separate channel")
        if not reasons:
            reasons.append(Reason(code="R00", text=f"No risk signal found: fraud risk is {p:.1%}, below the "
                                  f"{th['allow']:.2%} limit for allowing a total of ₹{total:,.0f}"))
        if action != "allow" and not would_pass:
            would_pass.append("the customer confirms the payment through a separate channel")
        return Decision(
            session_id=session.session_id, actor=actor,
            class_probs={c: round(float(v), 4) for c, v in zip(self.classes, probs)},
            unknown_automation=unknown, trust=max(0, min([100, round(100 * (1 - p)), *caps])), fraud_p=round(p, 5),
            action=action, amount=total, mandate=mandate, reasons=reasons,
            would_pass=would_pass if action != "allow" else [],
            components={k: round(v, 3) for k, v in comps.items()},
            latency_ms=round((time.perf_counter() - t0) * 1000, 2))
