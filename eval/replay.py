"""Replay a session payment by payment, as the live bank does.

At each payment the bank scores the session as it stands (events up to that payment) and acts:
- allow and step_up let the session go on; hold and block stop it, so later payments are never made;
- fraud loss is the matrix share of that payment's own amount under the action taken then;
- for an honest session friction is charged once, at the most severe action taken;
- a session with no payment is scored once, as a whole.
The same rule is applied to every baseline. The ledger only gets mandate use after a session ends, for the
payments that went through, so a payment is never counted twice (the prefix already holds earlier ones).
"""
from collections.abc import Callable
from dataclasses import dataclass

import jwt

from eval.metrics import ACTIONS
from warrant.contract import Decision, Record, Session

STOPS = ("hold", "block")
REPLAY_RULE = (
    "Each session is replayed payment by payment. At every payment the bank scores the session up to that "
    "payment. allow and step_up let it continue; hold and block stop it. Fraud loss is the matrix share of "
    "that payment's own amount under the action taken at that time. Honest sessions are charged friction once, "
    "at the most severe action taken. Baselines are replayed the same way. The Round 1 rule looks at each "
    "payment's own payee and amount. The strong rule uses the mandate check on the session so far. The ledger "
    "records mandate use once per session, for the payments that went through."
)



@dataclass
class Replay:
    full: Decision          # the whole session, for class, fraud probability, reasons and latency
    steps: list[Decision]   # one decision per payment (the whole-session decision if there is no payment)


def prefixes(session: Session) -> list[Session]:
    idx = [i for i, e in enumerate(session.events) if e.type == "transaction"]
    return [session.model_copy(update={"events": session.events[: i + 1]}) for i in idx] or [session]


def _jti(token: str | None) -> str | None:
    try:
        return jwt.decode(token or "", options={"verify_signature": False}).get("jti")
    except jwt.PyJWTError:
        return None


def replay_all(scorer, items: list[tuple[str, Record]], now_fn: Callable[[Record], float | None],
               ablate: tuple[str, ...] = ()) -> list[Replay]:
    """Score every session in time order with a fresh ledger that carries mandate use between sessions."""
    from warrant.mandate import MemoryLedger

    has_ledger = hasattr(scorer, "ledger")
    saved = getattr(scorer, "ledger", None)
    if has_ledger:
        scorer.ledger = MemoryLedger()
    order = sorted(range(len(items)), key=lambda i: (now_fn(items[i][1]) or 0.0, i))
    out: list[Replay | None] = [None] * len(items)
    try:
        for i in order:
            rec = items[i][1]
            now = now_fn(rec)
            full = scorer.score(rec.session, now, ablate=ablate)
            parts = prefixes(rec.session)
            steps = [full] if len(parts) == 1 and not rec.session.payments() else [
                scorer.score(p, now, ablate=ablate) for p in parts]
            out[i] = Replay(full, steps)
            if has_ledger and rec.session.payments():
                paid = 0
                for d in steps:
                    if d.action in STOPS:
                        break
                    paid += 1
                jti = _jti(rec.session.mandate)
                if paid and jti:
                    scorer.ledger.record(jti, rec.session.session_id, paid, now or 0.0)
    finally:
        if has_ledger:
            scorer.ledger = saved
    return out  # type: ignore[return-value]


def outcome(actions: list[str], amounts: list[float], fraud: bool,
            cost_fn: Callable[[str, float, bool], float]) -> tuple[str, float, int]:
    """(most severe action, cost, payments reached) for one policy on one session."""
    worst, cost, reached = "allow", 0.0, 0
    for a, amt in zip(actions, amounts, strict=True):
        reached += 1
        if ACTIONS.index(a) > ACTIONS.index(worst):
            worst = a
        if fraud:
            cost += cost_fn(a, amt, True)
        if a in STOPS:
            break
    if not fraud:
        cost = cost_fn(worst, 0.0, False)
    return worst, cost, reached
