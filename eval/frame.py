"""One row per scored session: truth, what the scorer said, and what each baseline would have done."""
import pandas as pd

from warrant.contract import Decision, Record

REAL = ("volunteer", "browser")
ORIGIN_GROUPS = {"real": REAL, "simulated": ("simulated",)}
BIG_AMOUNT = 5000.0  # Round 1 simple rule: new payee and amount over Rs 5,000 -> hold


def total_amount(rec: Record) -> float:
    return float(sum(e.amount or 0.0 for e in rec.session.payments()))


def has_new_payee(rec: Record, profiles: dict) -> bool:
    prof = profiles.get(rec.session.user_id)
    saved = prof.payees if prof else {}
    return any(e.payee not in saved for e in rec.session.payments())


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


def build_frame(items: list[tuple[str, Record, Decision]], profiles: dict, train_sources: set[str],
                train_attacks: set[str]) -> pd.DataFrame:
    rows = []
    for split, rec, dec in items:
        lab, ses = rec.label, rec.session
        amount, newp = total_amount(rec), has_new_payee(rec, profiles)
        m = dec.mandate
        rows.append({
            "session_id": ses.session_id, "split": split, "origin": lab.origin, "group": lab.group,
            "source": lab.source, "attack": lab.attack, "hard_mode": lab.hard_mode, "assistive": lab.assistive,
            "actor_true": lab.actor, "fraud_true": bool(lab.fraud),
            "actor_pred": dec.actor, "unknown_automation": dec.unknown_automation,
            "fraud_p": dec.fraud_p, "trust": dec.trust, "action": dec.action, "amount": amount,
            "latency_ms": dec.latency_ms, "n_reasons": len(dec.reasons),
            "mandate_status": m.status, "payee_listed": m.payee_listed, "new_payee": newp,
            "unseen_model": lab.source not in train_sources and lab.source.startswith("agent:"),
            "unseen_attack": lab.attack is not None and lab.attack not in train_attacks,
            "actor_rule": actor_rule(rec),
            "allow_all": "allow",
            "round1_rule": round1_rule(newp, amount),
            "strong_rule": strong_rule(newp, m.status, m.payee_listed),
            "rule_score": float(strong_rule(newp, m.status, m.payee_listed) != "allow"),
        })
    df = pd.DataFrame(rows)
    df["og"] = df.origin.map(lambda o: "real" if o in REAL else "simulated")
    return df
