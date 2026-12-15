import time
from typing import Any

import jwt

from warrant.contract import Decision, MandateResult, Reason, Session

from .db import exclude_session
from .sessions import State


class Recorder:
    """Stands in for the scorer while the first dataset is collected. Every payment goes through unscored."""
    recording = True

    def score(self, session: Session, now_s: float | None = None, *, ablate=()) -> Decision:
        total = sum(p.amount or 0 for p in session.payments())
        return Decision(session_id=session.session_id, actor="human", class_probs={}, unknown_automation=False,
                        trust=0, fraud_p=0, action="allow", amount=total, mandate=MandateResult(),
                        reasons=[Reason(code="REC", text="Recording only: no model is loaded, so this was not scored")],
                        would_pass=[], components={}, latency_ms=0)


def run(scorer: Any, session: Session, now: float) -> Decision:
    token = exclude_session.set(session.session_id)
    try:
        return scorer.score(session, now_s=now)
    finally:
        exclude_session.reset(token)


def row(decision: Decision, user_id: str, user_agent: str, scenario: str | None = None) -> dict:
    return {**decision.model_dump(by_alias=True, mode="json"), "created_at": time.time(),
            "user_id": user_id, "user_agent": user_agent, "scenario": scenario}


def claims(token: str | None) -> dict:
    """Unverified claims, for bookkeeping only. Trust comes from the scorer's own mandate check."""
    try:
        return jwt.decode(token, options={"verify_signature": False}) if token else {}
    except jwt.PyJWTError:
        return {}


def record_use(ledger, st: State, session: Session, decision: Decision, now: float) -> None:
    """Called only when money moves."""
    n = len(session.payments()) - st.recorded
    if n <= 0:
        return
    st.recorded += n
    jti = claims(session.mandate).get("jti")
    if decision.mandate.status == "ok" and jti:
        ledger.record(str(jti), session.session_id, n, now)
