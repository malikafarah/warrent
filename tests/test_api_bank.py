import json
import threading
import time

import pytest
from fastapi.testclient import TestClient
from test_api_support import click, make_client, mandate, start


@pytest.fixture
def cl(tmp_path):
    c, app = make_client(tmp_path)
    with c:
        yield c, app


def pay(c, sid, amount=10, payee="landlord", events=()):
    return c.post("/api/bank/pay", json={"session_id": sid, "payee": payee, "amount": amount, "events": list(events)})


def test_session_profile(cl):
    c, _ = cl
    r = c.post("/api/bank/session", json={"user_id": "U0001"}).json()
    p = r["profile"]
    assert p["user_id"] == "U0001" and p["name"] and p["balance"] > 0
    assert {x["id"] for x in p["payees"]} == {"landlord", "power_co"}
    assert c.post("/api/bank/session", json={"user_id": "U9999"}).status_code == 404
    assert c.post("/api/bank/session", json={"user_id": "bad id"}).status_code == 422


def test_events_accumulate_and_pay_scores_whole_session(cl):
    c, app = cl
    sid = start(c)
    assert c.post("/api/bank/events", json={"session_id": sid, "events": [click(1), click(2)]}).json() == {"count": 2}
    r = pay(c, sid, 40, events=[click(3)])
    assert r.status_code == 200 and r.json()["action"] == "allow" and r.json()["class"] == "human"
    seen = app.state.fake.seen[-1]
    assert [e.type for e in seen.events] == ["click", "click", "click", "transaction"]
    tx = seen.events[-1]
    assert (tx.payee, tx.amount, tx.mcc, tx.new_payee) == ("landlord", 40, "6513", False)
    assert pay(c, sid, 5, payee="stranger").status_code == 200
    last = app.state.fake.seen[-1].events[-1]
    assert last.new_payee is True and last.mcc == "P2P"


def test_scenario_round_trip(cl):
    c, app = cl
    sid = start(c, scenario="hijacked_agent")
    pay(c, sid, 10)
    other = start(c)
    pay(c, other, 10)
    assert c.get(f"/api/decisions/{sid}").json()["scenario"] == "hijacked_agent"
    assert c.get(f"/api/decisions/{other}").json()["scenario"] is None
    items = {i["session_id"]: i["scenario"] for i in c.get("/api/decisions").json()["items"]}
    assert items == {sid: "hijacked_agent", other: None}
    assert "scenario" not in app.state.fake.seen[-1].model_dump()
    assert c.post("/api/bank/session", json={"user_id": "U0001", "scenario": "bogus"}).status_code == 422


def test_unknown_and_expired_sessions_are_404(cl):
    c, app = cl
    assert c.post("/api/bank/events", json={"session_id": "guess", "events": [click()]}).status_code == 404
    assert pay(c, "guess").status_code == 404
    assert c.post("/api/bank/step-up", json={"session_id": "guess", "code": "000000"}).status_code == 404
    sid = start(c)
    app.state.ctx.sessions._items[sid].expires = time.time() - 1
    assert pay(c, sid).status_code == 404
    assert c.post("/api/bank/events", json={"session_id": sid, "events": [click()]}).status_code == 404


def test_event_cap(tmp_path):
    c, _ = make_client(tmp_path, max_events=5)
    with c:
        sid = start(c)
        ev = {"session_id": sid, "events": [click()] * 4}
        assert c.post("/api/bank/events", json=ev).json() == {"count": 4}
        assert c.post("/api/bank/events", json=ev).status_code == 422
        assert pay(c, sid).status_code == 200
        assert pay(c, sid).status_code == 422


def test_concurrent_appends_keep_every_event(cl):
    c, app = cl
    sid = start(c)
    def spam():
        t = TestClient(app)
        for _ in range(10):
            t.post("/api/bank/events", json={"session_id": sid, "events": [click()]})

    ts = [threading.Thread(target=spam) for _ in range(5)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(app.state.ctx.sessions.snapshot(sid)) == 50


def test_decision_stored_without_raw_events(cl):
    c, app = cl
    sid = start(c, client={"user_agent": "UA/1"})
    r = pay(c, sid, 10, events=[{"ts": 1, "type": "keystroke", "key": "q"}])
    row = c.get(f"/api/decisions/{sid}").json()
    assert row["class"] == "human" and row["user_id"] == "U0001" and row["user_agent"] == "UA/1" and row["created_at"]
    assert row["session_id"] == r.json()["session_id"]
    with app.state.ctx.db.conn() as db:
        dump = " ".join(str(tuple(x)) for t in ("decisions", "ledger") for x in db.execute(f"SELECT * FROM {t}"))
    assert "keystroke" not in dump and '"key"' not in dump
    assert c.get("/api/decisions/nope").status_code == 404


def test_decisions_list_filters_stats(cl):
    c, _ = cl
    for amt in (10, 20, 2000, 9000):
        pay(c, start(c), amt)
    d = c.get("/api/decisions", params={"limit": 3}).json()
    assert [i["action"] for i in d["items"]] == ["hold", "step_up", "allow"] and d["next_cursor"]
    d2 = c.get("/api/decisions", params={"limit": 3, "cursor": d["next_cursor"]}).json()
    assert len(d2["items"]) == 1 and d2["next_cursor"] is None
    assert len(c.get("/api/decisions", params={"action": "allow"}).json()["items"]) == 2
    assert c.get("/api/decisions", params={"action": "bogus"}).status_code == 422
    assert c.get("/api/decisions", params={"actor": "human", "limit": 200}).status_code == 200
    s = c.get("/api/stats").json()
    assert s["total"] == 4 and s["by_action"]["allow"] == 2 and s["by_class"] == {"human": 4}
    assert s["p50_ms"] == 1.5 and s["p95_ms"] == 1.5


def test_ledger_only_when_money_moves(cl):
    c, app = cl
    led = app.state.ctx.ledger
    sid = start(c, mandate=mandate("m1", max_txn=5))
    assert pay(c, sid, 10).json()["action"] == "allow"
    assert led.count("m1", 0) == 1
    assert pay(c, sid, 10).json()["mandate"]["status"] == "ok"
    assert led.count("m1", 0) == 2
    s2 = start(c, mandate=mandate("m2", max_txn=5))
    assert pay(c, s2, 9000).json()["action"] == "hold"
    assert led.count("m2", 0) == 0


def test_parallel_payments_cannot_both_use_last_slot(cl):
    c, app = cl
    sids = [start(c, mandate=mandate("last", max_txn=1)) for _ in range(8)]
    out, gate = [], threading.Barrier(8)

    def go(sid):
        gate.wait()
        out.append(pay(TestClient(app), sid, 10).json()["action"])

    ts = [threading.Thread(target=go, args=(s,)) for s in sids]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(out) == ["allow"] + ["hold"] * 7
    assert app.state.ctx.ledger.count("last", 0) == 1


def code_for(c, sid, user="U0001"):
    return next(m["code"] for m in c.get(f"/api/phone/{user}").json()["messages"] if m["session_id"] == sid)


def step(c, sid, code):
    return c.post("/api/bank/step-up", json={"session_id": sid, "code": code})


def test_step_up(cl):
    c, app = cl
    led = app.state.ctx.ledger
    sid = start(c, mandate=mandate("su", max_txn=3))
    assert step(c, sid, "000000").status_code == 409
    r = pay(c, sid, 2000)
    assert r.json()["action"] == "step_up"
    assert led.count("su", 0) == 0
    code = code_for(c, sid)
    assert len(code) == 6 and code.isdigit()
    wrong = "000000" if code != "000000" else "111111"
    assert step(c, sid, wrong).json() == {"paid": False}
    assert step(c, sid, code).json() == {"paid": True}
    assert led.count("su", 0) == 1
    assert step(c, sid, code).status_code == 409
    assert c.get("/api/phone/U0001").json() == {"messages": []}
    assert led.count("su", 0) == 1


def test_step_up_code_stays_off_the_wire(cl):
    c, _ = cl
    sid = start(c)
    r = pay(c, sid, 2000)
    code = code_for(c, sid)
    msg = c.get("/api/phone/U0001").json()["messages"][0]
    assert (msg["payee"], msg["amount"]) == ("landlord", 2000) and msg["created_at"] > 0
    assert c.get("/api/phone/U0002").json() == {"messages": []}
    for body in (r.text, c.get(f"/api/decisions/{sid}").text, c.get("/api/decisions").text, c.get("/api/stats").text):
        assert f'"{code}"' not in body and "step_up_code" not in body


def test_step_up_expires(cl):
    c, app = cl
    sid = start(c)
    pay(c, sid, 2000)
    code = code_for(c, sid)
    app.state.ctx.sessions._items[sid].code_expires = time.time() - 1
    assert c.get("/api/phone/U0001").json() == {"messages": []}
    assert step(c, sid, code).json() == {"paid": False}
    assert step(c, sid, code).status_code == 409


def test_step_up_locks_after_wrong_codes_and_rechecks_mandate(cl):
    c, app = cl
    sid = start(c)
    pay(c, sid, 2000)
    code = code_for(c, sid)
    bad = "000000" if code != "000000" else "111111"
    for _ in range(3):
        assert step(c, sid, bad).json() == {"paid": False}
    assert step(c, sid, code).status_code == 409
    a, b = (start(c, mandate=mandate("one", max_txn=1)) for _ in range(2))
    assert pay(c, a, 2000).json()["action"] == "step_up" and pay(c, b, 2000).json()["action"] == "step_up"
    assert step(c, a, code_for(c, a)).json() == {"paid": True}
    assert step(c, b, code_for(c, b)).json() == {"paid": False}
    assert app.state.ctx.ledger.count("one", 0) == 1


def test_broker_publishes_on_pay(cl):
    import asyncio
    c, app = cl
    got, sid2 = [], start(c)

    async def listen():
        it = app.state.ctx.broker.stream(keepalive_s=0.05)
        got.append(await anext(it))
        app.state.ctx.broker.bind(asyncio.get_running_loop())
        threading.Thread(target=lambda: pay(TestClient(app), sid2, 10)).start()
        while not any(g.startswith("event: decision") for g in got):
            got.append(await asyncio.wait_for(anext(it), 5))
        await it.aclose()

    asyncio.run(listen())
    ev = next(g for g in got if g.startswith("event: decision"))
    assert json.loads(ev.split("data: ")[1])["action"] == "allow"


def test_upi_payee_is_accepted_and_odd_ones_are_not(cl):
    c, app = cl
    sid = start(c)
    assert pay(c, sid, 5, payee="refund-desk@upi").status_code == 200
    assert app.state.fake.seen[-1].events[-1].payee == "refund-desk@upi"
    assert pay(c, sid, 5, payee="../../etc").status_code == 422


def test_client_cannot_send_payment_events(cl):
    c, _ = cl
    sid = start(c)
    fake = {"ts": 1, "type": "transaction", "payee": "x", "amount": 1}
    assert c.post("/api/bank/events", json={"session_id": sid, "events": [fake]}).status_code == 422
    assert pay(c, sid, 5, events=[fake]).status_code == 422


def test_first_collection_runs_without_a_model_and_shows_no_decision(tmp_path):
    c, _ = make_client(tmp_path, fake=False, collect=True)
    with c:
        sid = start(c, automation=True)
        r = pay(c, sid, 5).json()
        assert r["reasons"][0]["code"] == "REC"
        assert (tmp_path / "var" / "collected" / f"{sid}.json").is_file()
        assert c.get("/api/decisions").json()["items"] == []
