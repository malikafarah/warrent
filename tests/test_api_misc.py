import json

import pytest
from test_api_bank import pay
from test_api_support import click, make_client, start

from warrant.api import volunteers
from warrant.api.config import Settings


def files(tmp_path):
    return sorted(str(p.relative_to(tmp_path / "var")) for p in (tmp_path / "var").rglob("*")
                  if p.suffix in (".json", ".jsonl"))


def settings_for(tmp_path, **kw):
    return dict(data_dir=tmp_path / "data", **kw)


def trained(tmp_path):
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "meta.json").write_text("{}")


def test_nothing_collected_by_default(tmp_path):
    c, _ = make_client(tmp_path)
    with c:
        pay(c, start(c, volunteer={"pid": "p1", "consent": True}), 5)
        pay(c, start(c, automation=True), 5)
    assert files(tmp_path) == []


def test_recorder_needs_consent_or_declaration(tmp_path):
    c, app = make_client(tmp_path, collect=True)
    with c:
        no = start(c)
        assert pay(c, no, 5).status_code == 403
        assert pay(c, start(c, volunteer={"pid": "p2", "consent": False}), 5).status_code == 403
        assert pay(c, start(c, volunteer={"pid": "p1", "consent": True}), 5).status_code == 200
        assert pay(c, start(c, automation=True), 5).status_code == 200
    assert c.get("/api/stats").status_code == 200
    assert len(files(tmp_path)) == 2
    assert not app.state.fake.seen


def test_scored_mode_records_only_declared_sessions(tmp_path):
    trained(tmp_path)
    c, app = make_client(tmp_path, collect=True)
    with c:
        undeclared = start(c)
        assert pay(c, undeclared, 5).status_code == 200
        pay(c, start(c, volunteer={"pid": "p2", "consent": False}), 5)
        bot = start(c, automation=True)
        pay(c, bot, 5)
        assert c.get(f"/api/decisions/{undeclared}").status_code == 200
    assert files(tmp_path) == [f"collected/{bot}.json"]
    seen = app.state.fake.seen[-1].model_dump()
    assert "automation" not in seen and "scenario" not in seen


def test_collection_rules_and_consent_withdrawal(tmp_path):
    c, _ = make_client(tmp_path, collect=True)
    with c:
        vs = start(c, volunteer={"pid": "p1", "consent": True, "assistive": True})
        pay(c, vs, 5, events=[click(1)])
        pay(c, vs, 6)
        bot = start(c, automation=True)
        pay(c, bot, 5)
    assert files(tmp_path) == [f"collected/{bot}.json", "volunteers.jsonl"]
    lines = [json.loads(x) for x in (tmp_path / "var/volunteers.jsonl").read_text().splitlines()]
    assert len(lines) == 1 and lines[0]["label"]["group"] == "volunteer-p1" and lines[0]["label"]["assistive"]
    assert lines[0]["session"]["session_id"] == vs and len(lines[0]["session"]["events"]) == 3
    assert json.loads((tmp_path / f"var/collected/{bot}.json").read_text())["session"]["session_id"] == bot
    s = Settings(var_dir=tmp_path / "var", **settings_for(tmp_path))
    assert volunteers.delete("p1", s)["volunteers_jsonl"] == 1
    assert (tmp_path / "var/volunteers.jsonl").read_text() == ""
    assert volunteers.delete("p1", s)["volunteers_jsonl"] == 0


def test_withdrawal_reaches_every_store_and_blocks_late_writes(tmp_path):
    trained(tmp_path)
    c, app = make_client(tmp_path, collect=True)
    data = tmp_path / "data" / "sessions.jsonl"
    data.parent.mkdir()
    keep = {"label": {"group": "volunteer-p9"}}
    mine = {"label": {"group": "volunteer-p1"}}
    data.write_text(json.dumps(keep) + "\n" + json.dumps(mine) + "\n")
    with c:
        early = start(c, volunteer={"pid": "p1", "consent": True})
        pay(c, early, 5)
        other = start(c, volunteer={"pid": "p9", "consent": True})
        pay(c, other, 5)
        assert c.get(f"/api/decisions/{early}").status_code == 200
        r = volunteers.delete("p1", app.state.ctx.settings)
        assert r == {"volunteers_jsonl": 1, "data_sessions": 1, "decision_rows": 1}
        assert c.get(f"/api/decisions/{early}").status_code == 404
        assert c.get(f"/api/decisions/{other}").status_code == 200
        assert json.loads(data.read_text()) == keep
        assert pay(c, early, 7).status_code == 200
        assert c.get(f"/api/decisions/{early}").status_code == 404
        lines = (tmp_path / "var/volunteers.jsonl").read_text().splitlines()
        assert [json.loads(x)["session"]["session_id"] for x in lines] == [other]
        fresh = start(c, volunteer={"pid": "p1", "consent": True})
        pay(c, fresh, 5)
        assert c.get(f"/api/decisions/{fresh}").status_code == 200


def test_volunteer_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("WARRANT_VAR_DIR", str(tmp_path))
    monkeypatch.setenv("WARRANT_DATA_DIR", str(tmp_path / "data"))
    assert volunteers.main(["delete", "nobody"]) == 0
    out = capsys.readouterr().out
    assert "removed 0" in out and "retrain" in out
    assert volunteers.main(["delete", "bad id"]) == 2


def test_approval_token_file(tmp_path):
    c, app = make_client(tmp_path)
    f = tmp_path / "var" / "approval_token"
    assert f.stat().st_mode & 0o777 == 0o600
    token = f.read_text().strip()
    assert len(token) >= 32 and app.state.ctx.approval_token == token
    _, app2 = make_client(tmp_path)
    assert app2.state.ctx.approval_token == token
    with c:
        for path in ("/api/health", "/api/stats", "/api/decisions"):
            assert token not in c.get(path).text


def test_spa_fallback(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>")
    (dist / "assets" / "a.js").write_text("js")
    (dist / "bank").mkdir()
    (dist / "bank" / "index.html").write_text("<html>bank</html>")
    (tmp_path / "secret.txt").write_text("no")
    c, _ = make_client(tmp_path)
    with c:
        assert c.get("/dashboard/x").text == "<html>app</html>"
        assert c.get("/").text == "<html>app</html>"
        assert c.get("/assets/a.js").text == "js"
        assert c.get("/bank").text in ("<html>bank</html>", "<html>app</html>")
        assert c.get("/assets/missing.js").status_code == 404
        assert c.get("/api/nothing").status_code == 404
        assert "no" != c.get("/..%2fsecret.txt").text
        assert c.get("/api/health").json()["status"] == "ok"


def test_no_dist_is_404(tmp_path):
    c, _ = make_client(tmp_path)
    with c:
        assert c.get("/").status_code == 404


def test_results(tmp_path):
    c, _ = make_client(tmp_path)
    with c:
        assert c.get("/api/results").status_code == 404
        (tmp_path / "results.json").write_text('{"metrics": []}')
        assert c.get("/api/results").json() == {"metrics": []}


def test_mandates_need_customer_approval(tmp_path):
    pytest.importorskip("warrant.mandate")
    c, app = make_client(tmp_path)
    body = {"user_id": "U0001", "max_amount": 500, "payees": ["landlord"], "mccs": ["6513"], "max_txn": 2,
            "window_s": 3600, "ttl_s": 600}
    ok = {"X-Customer-Approval": app.state.ctx.approval_token}
    with c:
        assert c.post("/api/mandates", json=body).status_code == 403
        assert c.post("/api/mandates", json=body, headers={"X-Customer-Approval": "guess"}).status_code == 403
        assert c.post("/api/mandates", json=body, headers={"X-Customer-Approval": ""}).status_code == 403
        r = c.post("/api/mandates", json=body, headers=ok)
        assert r.status_code == 200 and r.json()["token"] and r.json()["jti"] and r.json()["expires_at"] > 0
        assert app.state.ctx.approval_token not in r.text
        assert c.post("/api/mandates", json={**body, "user_id": "U9999"}, headers=ok).status_code == 404
        assert c.post("/api/mandates", json={**body, "max_amount": -1}, headers=ok).status_code == 422
