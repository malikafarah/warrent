import pytest
from test_api_support import click, make_client

SESSION = {"session_id": "s1", "user_id": "U0001", "events": [click(1), click(2)]}
FLAT = {"events": [
    {"session_id": "s1", "user_id": "U0001", "timestamp": "2026-01-01T00:00:00Z", "event_type": "page_view",
     "path": "/home", "user_agent": "UA", "webdriver": True, "screen": [1, 2], "junk": 1},
    {"session_id": "s1", "user_id": "U0001", "timestamp": 1767225601.5, "event_type": "click", "target": "pay"},
]}


@pytest.fixture
def cl(tmp_path):
    c, app = make_client(tmp_path)
    with c:
        yield c, app


@pytest.mark.parametrize("path", ["/score", "/api/score"])
def test_full_session(cl, path):
    c, _ = cl
    r = c.post(path, json=SESSION)
    assert r.status_code == 200
    assert r.json()["class"] == "human" and r.json()["action"] == "allow"


def test_flat_form_mapping(cl):
    c, app = cl
    assert c.post("/score", json=FLAT).status_code == 200
    s = app.state.fake.seen[-1]
    assert (s.session_id, s.user_id) == ("s1", "U0001")
    assert s.client.user_agent == "UA" and s.client.webdriver and s.client.screen == (1, 2)
    assert [e.type for e in s.events] == ["page_view", "click"]
    assert s.events[0].ts == 1767225600000 and s.events[1].ts == 1767225601500


def test_score_does_not_store_or_record(cl):
    c, app = cl
    c.post("/score", json={**SESSION, "mandate": __import__("test_api_support").mandate()})
    assert c.get("/api/stats").json()["total"] == 0
    assert app.state.ctx.ledger.count("m1", 0) == 0


@pytest.mark.parametrize("body", [
    {}, {"events": []}, {"events": "x"}, [], "text",
    {**SESSION, "session_id": "bad id!"},
    {"session_id": "s", "user_id": "u", "events": [{"ts": 1, "type": "nope"}]},
    {"events": [{"event_type": "click", "timestamp": 1}]},
    {"events": [{"session_id": "a", "user_id": "u", "event_type": "click", "timestamp": 1},
                {"session_id": "b", "user_id": "u", "event_type": "click", "timestamp": 1}]},
    {"events": [{"session_id": "a", "user_id": "u", "event_type": "click", "timestamp": "never"}]},
    {"events": [{"session_id": "a", "user_id": "u", "event_type": "click", "timestamp": 1, "amount": "NaN"}]},
])
def test_invalid_is_422(cl, body):
    assert cl[0].post("/score", json=body).status_code == 422


def test_garbage_json_is_422(cl):
    r = cl[0].post("/score", content=b"{nope", headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_client_cannot_set_signature(cl):
    c, app = cl
    sig = {"present": True, "verified": True, "agent": "evil"}
    c.post("/score", json={**SESSION, "signature": sig})
    assert app.state.fake.seen[-1].signature.model_dump() == {"present": False, "verified": False, "agent": None}
    c.post("/score", json={**FLAT, "signature": sig}, headers={"Signature": "sig1=:AAAA:"})
    seen = app.state.fake.seen[-1].signature
    assert seen.present and not seen.verified and seen.agent is None


def test_untrained_model_is_503_and_health_ok(tmp_path):
    c, _ = make_client(tmp_path, fake=False)
    with c:
        assert c.post("/score", json=SESSION).status_code == 503
        r = c.get("/api/health")
        assert r.status_code == 200 and r.json() == {"status": "ok", "model_loaded": False}


def test_verified_signature_from_directory(tmp_path):
    import base64
    import json

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from warrant import signing
    key = Ed25519PrivateKey.generate()
    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    c, app = make_client(tmp_path)
    (tmp_path / "var" / "agents.json").write_text(json.dumps(
        {"k1": {"key": base64.urlsafe_b64encode(raw).decode(), "agent": "acme-agent"}}))
    with c:
        h = signing.sign("POST", "testserver", "/score", key, "k1")
        assert c.post("/score", json=SESSION, headers=h).status_code == 200
        sig = app.state.fake.seen[-1].signature
        assert (sig.present, sig.verified, sig.agent) == (True, True, "acme-agent")
        bad = signing.sign("POST", "testserver", "/score", key, "unknown")
        c.post("/score", json=SESSION, headers=bad)
        assert app.state.fake.seen[-1].signature.verified is False
