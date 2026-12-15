"""Step 7 - the full scoring path (dashed frame in Figure 1).

session -> features -> detector (+novelty) -> mandate check -> intent-fit
        -> fraud model p -> trust = 100(1-p) + reasons (SHAP) -> policy -> decision
"""
import pickle
import time

import numpy as np
import pandas as pd

from .features import extract, group_of
from .intent import IntentFit
from .mandate import MandateChecker
from .policy import decide, max_amount_for, thresholds
from .schema import Session
from .world import DATA, load_users

# reason codes: feature -> (code, text, direction) ; direction +1 = "high value is suspicious"
REASONS = {
    "teleport_click_share": ("R03", "click without pointer path"),
    "instant_fill_share": ("R02", "form fields filled instantly"),
    "paste_share": ("R02", "fields pasted rather than typed"),
    "flight_cv": ("R01", "typing rhythm unusually even"),
    "flight_entropy": ("R01", "typing rhythm unusually even"),
    "flight_human_z": ("R01", "typing speed outside human range"),
    "bigram_speedup": ("R14", "no human letter-pair rhythm in typing"),
    "hold_zero_share": ("R01", "keys released instantly"),
    "path_straightness": ("R03", "pointer paths unnaturally smooth"),
    "mouse_jerk": ("R03", "pointer motion lacks human jitter"),
    "move_interval_cv": ("R03", "pointer events perfectly regular"),
    "canary_hit": ("R11", "followed a hidden instruction only an AI can see"),
    "probe_ratio": ("R12", "slowed down on page with hidden text (reads page code)"),
    "fp_webdriver": ("R13", "browser reports automation (webdriver)"),
    "fp_headless_ua": ("R13", "headless browser"),
    "fp_default_viewport": ("R13", "automation-default window size"),
    "fp_plugins": ("R13", "browser fingerprint unusual"),
    "fp_tz_utc": ("R13", "time zone does not match customer"),
    "deep_link": ("R17", "jumped straight to payment pages"),
    "new_payee": ("R15", "payee never paid before"),
    "amount_vs_median": ("R16", "amount far above customer's usual"),
    "amount_log": ("R16", "large amount"),
    "intent_llr": ("R18", "payee unlikely for intent"),
    "intent_payee": ("R18", "payee unlikely for intent"),
    "intent_mcc": ("R18", "merchant category does not match stated intent"),
    "intent_amount": ("R18", "amount unusual for this kind of payment"),
    "n_payments": ("R19", "many payments in one session"),
    "payment_rate_per_h": ("R19", "rapid repeated payments"),
    "mandate_cap_use": ("R06", "amount close to mandate cap"),
    "n_fields": ("R24", "added a new payee during the session"),
    "dwell_mean": ("R22", "page timing unlike this customer's usual"),
    "dwell_entropy": ("R22", "page timing unlike this customer's usual"),
    "dwell_std": ("R22", "page timing unlike this customer's usual"),
    "duration_s": ("R22", "session length unusual"),
    "to_first_payment_s": ("R22", "unusual time to first payment"),
    "n_pages": ("R22", "unusual number of pages visited"),
    "n_clicks": ("R22", "unusual number of clicks"),
    "n_moves": ("R03", "unusual amount of pointer movement"),
    "moves_per_click": ("R03", "unusual pointer movement per click"),
    "n_events": ("R22", "unusual amount of activity"),
    "dwell_cv": ("R22", "page timing unlike this customer's usual"),
    "mandate_breach": ("R06", "payment breaks the mandate"),
    "has_mandate": ("R21", "no mandate presented"),
    "signed_request": ("R21", "requests not signed"),
    "max_idle_s": ("R22", "long idle gaps (possible coached / remote session)"),
}


class Scorer:
    def __init__(self, path=None, replay=None):
        b = pickle.load(open(path or DATA.parent / "models" / "warrant.pkl", "rb"))
        self.__dict__.update(b)
        self.users = load_users()
        self.fit = IntentFit(self.users)
        self.mandates = MandateChecker(replay)
        # warm-up: the first predict call pays one-time init (thread pools, JIT); do it at start-up
        # so the first live request is as fast as the rest
        Z = pd.DataFrame([{c: 0.0 for c in self.columns}])
        for _ in range(3):
            self.detector.predict_proba(Z); self.novelty.predict(Z)
            self.fraud.predict_proba(Z); self.explainer_model.predict(Z, pred_contrib=True)

    def score(self, session, now=None, ablate=()):
        t0 = time.perf_counter()
        if not isinstance(session, Session):
            session = Session.model_validate(session)
        m_res = self.mandates.check(session, now=now) if "mandate" not in ablate else (None, [], [])
        f = extract(session, m_res, self.fit if "intent" not in ablate else None, self.users)
        X = pd.DataFrame([f])[self.columns]
        if "fingerprint" in ablate:
            X[[c for c in X.columns if c.startswith("fp_")]] = -1
        if "traps" in ablate:
            X[["canary_hit", "probe_ratio"]] = [0, -1]

        # who is acting?
        probs = self.detector.predict_proba(X)[0]
        actor = self.classes[int(np.argmax(probs))]
        outlier = self.novelty.predict(X)[0] == -1
        if outlier and probs[0] < 0.8 and actor != "human" and probs.max() < 0.7:
            actor = "unknown_automation"

        # how risky?
        p = float(self.fraud.predict_proba(X)[0, 1])
        contrib = self.explainer_model.predict(X, pred_contrib=True)[0][:-1]   # TreeSHAP (log-odds)
        components = {}
        for name, c in zip(self.columns, contrib):
            g = group_of(name)
            components[g] = components.get(g, 0.0) + float(c)
        reasons, seen = [], set()
        _, m_reasons, would_pass = m_res
        reasons += m_reasons
        for i in np.argsort(-contrib):
            if contrib[i] <= 0.15 or len(reasons) >= 6:
                break
            name = self.columns[i]
            code, text = REASONS.get(name, ("R90", f"{name} unusual"))
            if name == "mandate_breach" and m_reasons:
                continue                      # already stated precisely by the mandate check
            if code not in seen:
                seen.add(code)
                reasons.append(f"{code} {text}")

        # do the pieces agree?  declared agent (signature/mandate) but moves like a human,
        # or presents no mandate yet looks like an agent
        declared = f["signed_request"] or f["has_mandate"]
        mismatch = None
        if declared and probs[0] > 0.5:
            mismatch = "R20 declares itself an agent but moves like a human (disguised automation)"
        elif not declared and probs[2] > 0.6 and session.payments():
            mismatch = "R21 behaves like an AI agent but carries no mandate or signature"
        if mismatch:
            reasons.insert(len(m_reasons), mismatch)
        if actor == "unknown_automation":
            reasons.insert(0, "R23 automation unlike anything seen in training")

        A = float(session.payments()[-1].amount) if session.payments() else 0.0
        action = decide(p, A, mandate_breach=bool(m_reasons))
        if mismatch and action == "allow":
            action = "step_up"
        if action != "allow" and not would_pass:
            lim_allow, lim_step = max_amount_for("allow", p), max_amount_for("step_up", p)
            if lim_allow >= 1:
                would_pass = [f"allowed without checks if the amount is ₹{lim_allow:,.0f} or less"]
            elif action in ("hold", "block") and lim_step >= 1:
                would_pass = [f"step-up instead of {action} if the amount is ₹{lim_step:,.0f} or less"]
            else:
                would_pass = ["no amount passes automatically: confirm the payee with the customer "
                              "through a separate channel"]
        if not reasons:
            reasons = ["R00 no risk signals above threshold"]
        return {
            "session_id": session.session_id,
            "class": actor,
            "class_probs": {c: round(float(v), 3) for c, v in zip(self.classes, probs)},
            "novel": bool(outlier),
            "trust": int(round(100 * (1 - p))),
            "fraud_p": round(p, 4),
            "action": action,
            "amount": A,
            "thresholds": {k: round(v, 4) for k, v in thresholds(A).items()},
            "mandate_ok": not m_reasons if session.mandate else None,
            "reasons": reasons,
            "would_pass": would_pass,
            "components": {k: round(-v, 2) for k, v in sorted(components.items())},  # + = adds trust
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
        }
