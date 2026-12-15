"""One row per scored session: truth, what the scorer said, and what each baseline would have done."""
import pandas as pd

from eval.replay import Replay, outcome
from warrant.contract import Record

REAL = ("volunteer", "browser")
ORIGIN_GROUPS = {"real": REAL, "simulated": ("simulated",)}
BIG_AMOUNT = 5000.0  # Round 1 simple rule: new payee and amount over Rs 5,000 -> hold


def payments(rec: Record) -> list[tuple[str | None, float]]:
    return [(e.payee, float(e.amount or 0.0)) for e in rec.session.payments()]


def total_amount(rec: Record) -> float:
    return float(sum(a for _, a in payments(rec)))


def new_payee_flags(rec: Record, profiles: dict) -> list[bool]:
    prof = profiles.get(rec.session.user_id)
    saved = prof.payees if prof else {}
    return [p not in saved for p, _ in payments(rec)]


def actor_rule(rec: Record) -> str:
    """Weakest honest baseline for who is acting: a webdriver or headless browser is a bot, all else human."""
    c = rec.session.client
    return "scripted_bot" if c.webdriver or "headless" in c.user_agent.lower() else "human"


def round1_rule(new_payee: bool, amount: float) -> str:
    return "hold" if new_payee and amount > BIG_AMOUNT else "allow"


def strong_rule(new_payee: bool, mandate_status: str, payee_listed: bool) -> str:
    """Mandate breach (or invalid mandate), or a new payee the mandate does not list -> block."""
    if mandate_status in ("breach", "invalid") or (new_payee and not payee_listed):
        return "block"
    return "allow"


def build_frame(items: list[tuple[str, Record, Replay]], profiles: dict, train_sources: set[str],
                train_attacks: set[str], cost_fn) -> pd.DataFrame:
    rows = []
    for split, rec, rp in items:
        lab, ses, dec = rec.label, rec.session, rp.full
        pays, newf = payments(rec), new_payee_flags(rec, profiles)
        amounts = [a for _, a in pays] or [0.0]
        newf = newf or [False]
        steps = rp.steps
        acts = {
            "action": [d.action for d in steps],
            "allow_all": ["allow"] * len(steps),
            "round1_rule": [round1_rule(n, a) for n, a in zip(newf, amounts, strict=True)],
            "strong_rule": [strong_rule(n, d.mandate.status, d.mandate.payee_listed)
                            for n, d in zip(newf, steps, strict=True)],
        }
        row = {
            "session_id": ses.session_id, "split": split, "origin": lab.origin, "group": lab.group,
            "source": lab.source, "attack": lab.attack, "hard_mode": lab.hard_mode, "assistive": lab.assistive,
            "actor_true": lab.actor, "fraud_true": bool(lab.fraud),
            "actor_pred": dec.actor, "unknown_automation": dec.unknown_automation,
            "fraud_p": dec.fraud_p, "trust": dec.trust, "amount": total_amount(rec),
            "latency_ms": dec.latency_ms, "n_reasons": len(dec.reasons),
            "mandate_status": dec.mandate.status,
            "payee_breach": any(v.code == "R07" for v in dec.mandate.violations),
            "mandate_breach": dec.mandate.status in ("breach", "invalid"),
            "unseen_model": lab.source not in train_sources and lab.source.startswith("agent:"),
            "unseen_attack": lab.attack is not None and lab.attack not in train_attacks,
            "actor_rule": actor_rule(rec),
            "payments_reached": 0,
        }
        for name, a in acts.items():
            worst, cost, reached = outcome(a, amounts, bool(lab.fraud), cost_fn)
            row[name], row[f"cost_{name}"] = worst, cost
            if name == "action":
                row["payments_reached"] = reached
                row["leaks"] = sum(d.mandate.status in ("breach", "invalid") and d.action in ("allow", "step_up")
                                   for d in steps[:reached])
        row["breach_payments_all"] = sum(d.mandate.status in ("breach", "invalid") for d in steps)
        row["rule_score"] = float(row["strong_rule"] != "allow")
        rows.append(row)
    df = pd.DataFrame(rows)
    df["og"] = df.origin.map(lambda o: "real" if o in REAL else "simulated")
    return df
