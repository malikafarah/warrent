"""Shared helpers for the API tests: a fake scorer wired in through the FastAPI dependencies."""
import jwt
from fastapi.testclient import TestClient

from warrant.api.config import Settings
from warrant.api.deps import get_profiles, get_scorer
from warrant.api.main import create_app
from warrant.contract import Decision, MandateResult, Profile, Reason

PROFILES = {
    "U0001": Profile(user_id="U0001", payees={"landlord": "6513", "power_co": "4900"}, history=[]),
    "U0002": Profile(user_id="U0002", payees={"shop": "5411"}, history=[]),
}


def mandate(jti="m1", max_txn=1) -> str:
    return jwt.encode({"jti": jti, "max_txn": max_txn}, "x", algorithm="HS256")


class FakeScorer:
    """allow unless: amount > 1000 -> step_up, amount > 5000 -> hold, mandate over its max_txn -> hold."""

    def __init__(self, ledger):
        self.ledger, self.seen = ledger, []

    def score(self, session, now_s=None, *, ablate=()):
        self.seen.append(session)
        total = sum(e.amount or 0 for e in session.payments())
        mand = MandateResult()
        action = "allow"
        if session.mandate:
            c = jwt.decode(session.mandate, options={"verify_signature": False})
            used = self.ledger.count(c["jti"], 0) + len(session.payments())
            mand = MandateResult(status="ok" if used <= c["max_txn"] else "breach")
            if mand.status == "breach":
                action = "hold"
        if action == "allow" and total > 5000:
            action = "hold"
        elif action == "allow" and total > 1000:
            action = "step_up"
        return Decision(session_id=session.session_id, actor="human", class_probs={"human": 1.0},
                        unknown_automation=False, trust=80, fraud_p=0.1, action=action, amount=total,
                        mandate=mand, reasons=[Reason(code="fake", text="fake")], would_pass=[], components={},
                        latency_ms=1.5)


def make_client(tmp_path, *, fake=True, **kw):
    s = Settings(var_dir=tmp_path / "var", web_dist=tmp_path / "dist", results_path=tmp_path / "results.json",
                 model_dir=tmp_path / "models", data_dir=tmp_path / "data", **kw)
    app = create_app(s)
    scorer = FakeScorer(app.state.ctx.ledger)
    app.dependency_overrides[get_profiles] = lambda: PROFILES
    if fake:
        app.dependency_overrides[get_scorer] = lambda: scorer
    app.state.fake = scorer
    return TestClient(app), app


def start(c, user="U0001", **kw):
    r = c.post("/api/bank/session", json={"user_id": user, **kw})
    assert r.status_code == 200, r.text
    return r.json()["session_id"]


def click(ts=1000):
    return {"ts": ts, "type": "click", "target": "pay"}
