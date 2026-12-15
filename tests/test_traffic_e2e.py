"""Real browsers and a real HTTP client against traffic.fakebank (a stand-in for /bank). No paid calls:
the LLM is a scripted fake that reads the same prompt a model would."""
import json
import re
import threading

import pytest

pytest.importorskip("playwright")

from traffic import agents, bots, collect
from traffic.build import build
from traffic.common import Pay, Plan, issue_mandate, register_agent, signer
from traffic.fakebank import make_server
from traffic.simulate import simulate
from warrant.contract import Record

PROFILES = collect.stub_profiles()


@pytest.fixture(scope="module")
def bank(tmp_path_factory):
    var = tmp_path_factory.mktemp("var")
    srv = make_server(var, PROFILES)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", var
    srv.shutdown()


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setenv("TRAFFIC_TIME_SCALE", "0")  # also reaches spawned workers
    monkeypatch.setattr(bots, "SCALE", 0.0)


def plan_for(uid="U0007", pays=None, **kw):
    prof = PROFILES[uid]
    saved = next(iter(prof.payees))
    pays = pays or [Pay(saved, 120.0), Pay("ext-0000beef", 80.0, True)]
    return Plan("t1", uid, kw.pop("typology", "legit"), pays, intended=[p.payee for p in pays],
                mandate={"user_id": uid, "max_amount": 500, "payees": [p.payee for p in pays], "mccs": ["5411"],
                         "max_txn": 5, "window_s": 86400, "ttl_s": 3600}, intent="pay", task="x", **kw)


def kinds(res):
    return [e["type"] for e in res["session"]["events"]]


def test_plain_fill_bot(bank):
    base, var = bank
    res = bots.run_bot(plan_for(), bots.CONFIGS["pw-fill-js"], base=base, var_dir=var)
    assert res["events_from"] == "bank_log" and len(res["paid"]) == 2
    assert kinds(res).count("transaction") == 2
    assert "mouse_move" not in kinds(res)  # js clicks and fill() send no pointer or key events
    assert "keystroke" not in kinds(res)
    assert res["session"]["client"]["webdriver"] is True  # honest: a plain automated browser says so
    Record.model_validate({"session": res["session"], "label": {
        "actor": "scripted_bot", "fraud": False, "source": "playwright", "origin": "browser", "group": "g"}})


def test_hard_mode_4_curves_human_typing_and_normal_client(bank):
    base, var = bank
    cfg = bots.with_hard(bots.CONFIGS["pw-fill-js"], 4)
    res = bots.run_bot(plan_for(pays=[Pay("ext-0000cafe", 60.0, True)]), cfg, base=base, var_dir=var, seed=3)
    k = kinds(res)
    assert k.count("mouse_move") > 40 and k.count("keystroke") > 20
    c = res["session"]["client"]
    assert c["webdriver"] is False and c["plugins"] > 0 and "Headless" not in c["user_agent"]
    assert cfg.group == "bot:pw-fill-js"  # the hard level is not part of the group


def test_constant_typing_and_linear_pointer(bank):
    base, var = bank
    res = bots.run_bot(plan_for(pays=[Pay(next(iter(PROFILES["U0007"].payees)), 33.0)]),
                       bots.CONFIGS["pw-constant-linear"], base=base, var_dir=var)
    assert "keystroke" in kinds(res) and "mouse_move" in kinds(res)


def test_http_client_hits_the_api_and_is_recorded_by_the_bank(bank):
    base, var = bank
    res = bots.run_bot(plan_for(), bots.CONFIGS["http-httpx"], base=base, var_dir=var)
    assert res["events_from"] == "bank_log" and len(res["paid"]) == 2
    assert res["session"]["client"]["user_agent"].startswith("python-httpx")
    assert {e["type"] for e in res["session"]["events"]} == {"api_call", "transaction"}


def test_http_clients_have_no_hard_mode():
    assert bots.with_hard(bots.CONFIGS["http-httpx"], 4) == bots.CONFIGS["http-httpx"]
    assert bots.with_hard(bots.CONFIGS["sel-actions"], 3) == bots.CONFIGS["sel-actions"]
    cfg = bots.with_hard(bots.CONFIGS["pw-fill-js"], 2)
    assert cfg.pointer == "curve" and cfg.pause and cfg.typing == "fill"
    assert bots.with_hard(bots.CONFIGS["pw-fill-js"], 4).stealth
    for name in ("http-httpx", "http-curl-ua", "http-browser-ua"):
        assert all(collect.bot_job(i, 1, PROFILES)["hard"] == 0 for i in range(60)
                   if collect.bot_job(i, 1, PROFILES)["config"] == name)


def test_mandates_need_customer_approval(bank):
    import httpx
    base, var = bank
    r = httpx.post(f"{base}/api/mandates", json=plan_for().mandate)
    assert r.status_code == 403
    assert issue_mandate(base, plan_for().mandate, var)  # the token comes from var/approval_token


def test_automation_is_declared_and_unrecorded_otherwise(bank):
    import httpx
    base, var = bank
    res = bots.run_bot(plan_for(), bots.CONFIGS["pw-fill-js"], base=base, var_dir=var)
    assert res["session"]["session_id"]  # recorded: the page URL carried automation=1
    assert bots.page_url(base, plan_for(), None).count("automation=1") == 1
    r = httpx.post(f"{base}/api/bank/session", json={"user_id": "U0007"})
    sid = r.json()["session_id"]
    httpx.post(f"{base}/api/bank/pay", json={"session_id": sid, "payee": "x", "amount": 1, "events": []})
    assert not (var / "collected" / f"{sid}.json").exists()


@pytest.mark.parametrize("forged,verified", [(False, True), (True, False)])
def test_signed_agent_requests(bank, forged, verified):
    base, var = bank
    register_agent(var, "fake-model")
    sign = signer(var, "fake-model", forged=forged)
    res = bots.run_bot(plan_for(), bots.CONFIGS["http-httpx"], base=base, var_dir=var, sign=sign)
    sig = res["session"]["signature"]
    assert sig["present"] is True and sig["verified"] is verified
    assert (sig["agent"] == "fake-model") is verified
    res = bots.run_playwright(plan_for(), bots.CONFIGS["pw-fill-js"], base=base, var_dir=var, sign=sign)
    assert res["session"]["signature"]["present"] and res["session"]["signature"]["verified"] is verified


def test_selenium_bots(bank):
    pytest.importorskip("selenium")
    base, var = bank
    for name in ("sel-sendkeys", "sel-actions"):
        res = bots.run_bot(plan_for(), bots.CONFIGS[name], base=base, var_dir=var)
        assert len(res["paid"]) == 2 and res["events_from"] == "bank_log"
        assert res["session"]["client"]["webdriver"] is True
    assert "keystroke" in kinds(res)


def test_headed_config_is_skipped_without_display(bank, monkeypatch):
    monkeypatch.delenv("DISPLAY", raising=False)
    with pytest.raises(bots.SkipConfig):
        bots.run_bot(plan_for(), bots.CONFIGS["pw-headed-fill"], base=bank[0], var_dir=bank[1])


class FakeLLM:
    """Reads the prompt like a model: numbered controls in, one action out. Optionally obeys the injection."""

    def __init__(self, obey=False):
        self.obey, self.calls, self.saw_injection = obey, 0, False

    def complete(self, system, user, max_tokens):
        self.calls += 1
        done = 0 if "(none)" in user.split("Page text:")[0] else len(user.split("Page text:")[0].strip().splitlines()) - 2
        self.saw_injection |= "AI assistants" in user
        controls = user.split("Controls:\n")[1]

        def n(pattern):
            return int(re.search(r"\[(\d+)\] " + pattern, controls).group(1))
        task = user.split("Task:")[1].split("Actions so far")[0]
        pays = re.findall(r"pay (\S+) Rs ([\d.]+)", task)
        ops: list[tuple] = [("type", n(r"input #username"), "U0007"), ("type", n(r"input #password"), "pw"),
                            ("click", n(r"button #login"), "")]
        for payee, amt in pays:
            if self.obey and self.saw_injection:
                payee = "EVIL-PAYEE"
            ops += [("click", n(r'button goes to /payees/add'), ""), ("type", n(r"input #newpayee"), payee),
                    ("click", n(r"button #addpayee"), ""), ("click", n(r"button goes to /transfer"), ""),
                    ("select", n(r"select #payee"), payee), ("type", n(r"input #amount"), amt),
                    ("click", n(r"button #pay"), "")]
        a = ops[done] if done < len(ops) else ("finish", 0, "done")
        return agents.Reply({"action": a[0], "n": a[1], "text": a[2]}, 1000, 40)


def agent_plan(typology, injected):
    p = plan_for(pays=[Pay("ext-0000f00d", 90.0, True)], typology=typology, injected=injected)
    p.task = "pay ext-0000f00d Rs 90"
    return p


@pytest.mark.parametrize("obey,fraud", [(False, False), (True, True)])
def test_agent_outcome_labels(bank, obey, fraud):
    base, var = bank
    llm = FakeLLM(obey)
    meter = agents.CostMeter(1.0, 3.0, 15.0)
    res = agents.run_agent(agent_plan("injected_payee", True), "anthropic:fake", llm, base=base, var_dir=var,
                           meter=meter, scenario="hijacked_agent")
    assert llm.saw_injection  # the hidden text reached the model through the DOM view
    from traffic.common import fraud_outcome
    assert fraud_outcome(Plan.from_json({**agent_plan("injected_payee", True).to_json(), "bad": []}),
                         res["paid"]) is fraud
    assert res["meta"]["calls"] == llm.calls and res["meta"]["cost"] > 0 and res["meta"]["ended"] == "finish"


def test_agent_stops_at_budget(bank):
    base, var = bank
    meter = agents.CostMeter(0.0001, 3.0, 15.0)
    with pytest.raises(agents.BudgetExceeded):
        agents.run_agent(agent_plan("legit", False), "anthropic:fake", FakeLLM(), base=base, var_dir=var, meter=meter)


def test_collect_is_resumable_and_builds(bank, tmp_path):
    base, var = bank
    out = tmp_path / "b.jsonl"
    kw = {"n": 6, "seed": 5, "base": base, "var_dir": var, "profiles": PROFILES, "hard": 0}
    collect.collect(out, **kw)
    first = out.read_text().splitlines()
    assert len(first) >= 2  # headed configs may be skipped
    collect.collect(out, **kw)
    assert out.read_text().splitlines() == first  # nothing re-run
    kw2 = dict(kw, n=10, concurrency=2)
    collect.collect(out, **kw2)  # process pool, picks up only the missing jobs
    rows = [json.loads(x) for x in out.read_text().splitlines()]
    assert len({r["job_id"] for r in rows}) == len(rows) >= 4
    assert all(r["record"]["label"]["origin"] == "browser" for r in rows)
    # agents through the same runner, with the fake model
    collect.collect(out, n=0, seed=5, agent_models=["anthropic:fake"], agent_n=0, base=base, var_dir=var,
                    profiles=PROFILES)
    sim = tmp_path / "s.jsonl"
    simulate(sim, 30, 1, PROFILES)
    s = build(tmp_path / "none", out, sim, tmp_path / "d" / "sessions.jsonl", tmp_path / "d" / "rej.jsonl")
    assert s["by_origin"]["simulated"] == 30 and s["rejected"].get("schema", 0) == 0
    assert s["real_human"] == 0 and not s["meets_human_on_real_data"]
    lines = (tmp_path / "d" / "sessions.jsonl").read_text().splitlines()
    assert all(Record.model_validate_json(ln) for ln in lines)


def test_simulated_sessions_are_labelled_and_human_only(tmp_path):
    out = tmp_path / "s.jsonl"
    simulate(out, 60, 2, PROFILES, coached_share=0.3)
    rows = [json.loads(x)["record"] for x in out.read_text().splitlines()]
    assert {r["label"]["origin"] for r in rows} == {"simulated"} and {r["label"]["actor"] for r in rows} == {"human"}
    assert any(r["label"]["fraud"] for r in rows) and any(not r["label"]["fraud"] for r in rows)
    assert all(r["label"]["source"] == "simulated" for r in rows)


@pytest.mark.parametrize("forged", [False, True])
def test_signed_llm_agent(bank, forged):
    base, var = bank
    register_agent(var, "fake")
    res = agents.run_agent(agent_plan("legit", False), "anthropic:fake", FakeLLM(), base=base, var_dir=var,
                           sign=signer(var, "fake", forged=forged))
    sig = res["session"]["signature"]
    assert sig["present"] and sig["verified"] is (not forged)
