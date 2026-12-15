"""API integration tests: scoring endpoint, bank flow, mandates, stats, live WebSocket feed."""
import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/t.db"
os.environ["REDIS_URL"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _login(client, mandate=None):
    r = client.post("/api/bank/start", json={"username": "U0001", "fingerprint": {"ua": "Chrome/120", "webdriver": False},
                                              "mandate": mandate, "intent": "pay my electricity bill"})
    assert r.status_code == 200
    return r.json()


def test_health(client):
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and h["model_loaded"] and h["cache"] == "memory"


def test_demo_sessions_score_through_the_brief_api(client):
    demos = client.get("/api/demo/sessions").json()
    assert set(demos) == {"human", "honest_agent", "hijacked_agent"}
    for d in demos.values():
        r = client.post("/score?now=1750003600", json=d)      # unprefixed route named in the brief
        assert r.status_code == 200
        body = r.json()
        assert set(body) >= {"class", "trust", "action", "reasons", "latency_ms"}
        assert body["reasons"] and 0 <= body["trust"] <= 100


def test_bank_flow_persists_decision_and_streams_it(client):
    me = _login(client)
    payee = me["payees"][0]["id"]
    with client.websocket_connect("/api/ws/decisions") as ws:
        r = client.post("/api/bank/pay", json={"session_id": me["session_id"], "payee": payee, "amount": 300, "events": []})
        assert r.status_code == 200 and r.json()["action"] in {"allow", "step_up", "hold", "block"}
        msg = ws.receive_json()
        assert msg["session_id"] == me["session_id"] and msg["type"] == "decision"
    rows = client.get("/api/decisions").json()
    assert any(x["session_id"] == me["session_id"] for x in rows)
    st = client.get("/api/stats").json()
    assert st["total"] >= 1 and st["with_reasons_pct"] == 100.0


def test_mandate_breach_is_never_allowed_through_the_api(client):
    tok = client.post("/api/mandates", json={"username": "U0001", "max_amount": 1000, "payees": ["4900-U0001-0"],
                                             "mccs": ["4900"], "max_txn": 1}).json()["mandate"]
    me = _login(client, tok)
    r = client.post("/api/bank/pay", json={"session_id": me["session_id"], "payee": "ATTACKER@upi", "amount": 900, "events": []}).json()
    assert r["action"] in ("hold", "block") and any(x.startswith("R07") for x in r["reasons"])


def test_mandate_replay_is_rejected(client):
    tok = client.post("/api/mandates", json={"username": "U0001", "max_amount": 5000, "payees": ["4900-U0001-0"],
                                             "mccs": ["4900"], "max_txn": 5}).json()["mandate"]
    first, second = _login(client, tok), _login(client, tok)
    pay = lambda s: client.post("/api/bank/pay", json={"session_id": s["session_id"], "payee": "4900-U0001-0", "amount": 500, "events": []}).json()
    pay(first)
    r = pay(second)
    assert any(x.startswith("R10") for x in r["reasons"]) and r["action"] in ("hold", "block")


def test_unknown_session_404(client):
    assert client.post("/api/bank/events", json={"session_id": "nope", "events": []}).status_code == 404
