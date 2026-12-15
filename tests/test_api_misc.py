import json

import pytest
from test_api_bank import pay
from test_api_support import click, make_client, start

from warrant.api import volunteers
from warrant.api.config import Settings


def files(tmp_path):
    return sorted(str(p.relative_to(tmp_path / "var")) for p in (tmp_path / "var").rglob("*")
                  if p.suffix in (".json", ".jsonl"))


def test_nothing_collected_by_default(tmp_path):
    c, _ = make_client(tmp_path)
    with c:
        pay(c, start(c, volunteer={"pid": "p1", "consent": True}), 5)
        pay(c, start(c), 5)
    assert files(tmp_path) == []


def test_collection_rules_and_consent_withdrawal(tmp_path):
    c, _ = make_client(tmp_path, collect=True)
    with c:
        vs = start(c, volunteer={"pid": "p1", "consent": True, "assistive": True})
        pay(c, vs, 5, events=[click(1)])
        pay(c, vs, 6)
        pay(c, start(c, volunteer={"pid": "p2", "consent": False}), 5)
        bot = start(c)
        pay(c, bot, 5)
    assert files(tmp_path) == [f"collected/{bot}.json", "volunteers.jsonl"]
    lines = [json.loads(x) for x in (tmp_path / "var/volunteers.jsonl").read_text().splitlines()]
    assert len(lines) == 1 and lines[0]["label"]["group"] == "volunteer-p1" and lines[0]["label"]["assistive"]
    assert lines[0]["session"]["session_id"] == vs and len(lines[0]["session"]["events"]) == 3
    assert json.loads((tmp_path / f"var/collected/{bot}.json").read_text())["session"]["session_id"] == bot
    s = Settings(var_dir=tmp_path / "var")
    assert volunteers.delete("p1", s) == 1
    assert (tmp_path / "var/volunteers.jsonl").read_text() == ""
    assert volunteers.delete("p1", s) == 0


def test_volunteer_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("WARRANT_VAR_DIR", str(tmp_path))
    assert volunteers.main(["delete", "nobody"]) == 0
    assert "removed 0" in capsys.readouterr().out
    assert volunteers.main(["delete", "bad id"]) == 2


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


def test_mandates_with_real_core(tmp_path):
    pytest.importorskip("warrant.mandate")
    c, _ = make_client(tmp_path)
    body = {"user_id": "U0001", "max_amount": 500, "payees": ["landlord"], "mccs": ["6513"], "max_txn": 2,
            "window_s": 3600, "ttl_s": 600}
    with c:
        r = c.post("/api/mandates", json=body)
        assert r.status_code == 200 and r.json()["token"] and r.json()["jti"] and r.json()["expires_at"] > 0
        assert c.post("/api/mandates", json={**body, "user_id": "U9999"}).status_code == 404
        assert c.post("/api/mandates", json={**body, "max_amount": -1}).status_code == 422


def test_mandate_can_list_a_upi_payee(tmp_path):
    from test_api_support import make_client
    c, _ = make_client(tmp_path)
    with c:
        body = {"user_id": "U0001", "max_amount": 100, "payees": ["solar-co@upi"], "mccs": ["P2P"], "max_txn": 1,
                "window_s": 60, "ttl_s": 60}
        assert c.post("/api/mandates", json=body).status_code == 200
