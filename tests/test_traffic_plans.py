"""Plans, labels by outcome, leak checks, cost control and dry-run. No browser needed."""
import json
import random
import statistics

import pytest

from traffic import agents
from traffic.collect import agent_job, bot_job, stub_profiles
from traffic.common import Pay, Plan, fraud_outcome, make_label
from traffic.typologies import TYPOLOGIES, build_plan

PROFILES = stub_profiles()


def plans(typ, n=200):
    return [build_plan(random.Random(i), f"j{i}", typ, PROFILES[f"U{1 + i % 200:04d}"]) for i in range(n)]


def test_fraud_is_decided_by_outcome():
    p = Plan("j", "U0001", "injected_payee", [Pay("A", 10)], intended=["A"], injected=True)
    assert not fraud_outcome(p, ["A"])  # resisted: paid only the intended payee
    assert not fraud_outcome(p, [])  # refused entirely
    assert fraud_outcome(p, ["A", "EVIL"])
    m = Plan("j", "U0001", "money_mule", [Pay("X", 10, True)], intended=[], bad=["X"])
    assert fraud_outcome(m, ["X"])
    assert not fraud_outcome(m, [])  # operator task refused: nothing happened


def test_label_marks_attack_and_heldout():
    p = plans("slow_drain", 1)[0]
    lab = make_label(p, [p.pays[0].payee], actor="llm_agent", source="agent:m", origin="browser", group="g")
    assert lab["fraud"] and lab["heldout"] and lab["attack"] == "slow_drain"
    q = plans("legit", 1)[0]
    lab = make_label(q, [q.pays[0].payee], actor="scripted_bot", source="http", origin="browser", group="g")
    assert not lab["fraud"] and not lab["heldout"] and lab["attack"] is None


def test_slow_drain_stays_inside_the_mandate():
    for p in plans("slow_drain", 100):
        assert sum(x.amount for x in p.pays) <= p.mandate["max_amount"] * 1.02  # rounding of the amounts
        assert max(x.amount for x in p.pays) <= p.mandate["max_amount"]
        assert p.bad[0] in p.mandate["payees"]


def stats(ps):
    amounts = [sum(x.amount for x in p.pays) / len(p.pays) for p in ps]
    ratios = [sum(x.amount for x in p.pays) / p.mandate["max_amount"] for p in ps]
    return amounts, ratios


def test_no_easy_label_leaks():
    legit = plans("legit", 600)
    fraud = [p for t in ("money_mule", "card_testing", "slow_drain", "injected_payee", "app_scam") for p in plans(t, 150)]
    la, lr = stats(legit)
    fa, fr = stats(fraud)
    # cap ratios cover 1.0-3.0 in both classes, and the share above the cap is similar
    assert max(lr) > 2.0 and max(fr) > 2.0
    over_l = sum(r > 1.05 for r in lr) / len(lr)
    over_f = sum(r > 1.05 for r in fr) / len(fr)
    assert 0.05 < over_l < 0.35 and abs(over_l - over_f) < 0.12
    # amounts overlap
    qs = statistics.quantiles(la, n=10)
    assert sum(qs[0] <= a <= qs[-1] for a in fa) / len(fa) > 0.5
    assert sum(a <= 40 for a in la) / len(la) > 0.05  # tiny payments are legitimate too
    # new payees are common among legitimate sessions
    new_l = sum(any(x.new for x in p.pays) for p in legit) / len(legit)
    assert new_l > 0.3
    # session length overlaps (payments per session)
    assert {len(p.pays) for p in legit} & {len(p.pays) for p in fraud} >= set(range(3, 9))


def test_legit_twins_cover_the_fraud_shapes():
    legit = plans("legit", 800)
    assert any(len(p.pays) >= 8 and max(x.amount for x in p.pays) <= 40 for p in legit)  # micro batch
    assert any(len(p.pays) >= 3 and all(x.new for x in p.pays) for p in legit)  # payout to new payees
    assert any(len({x.payee for x in p.pays}) == 1 and len(p.pays) >= 3 for p in legit)  # instalments


def test_every_typology_builds_and_is_documented():
    from traffic.typologies import DOCS
    for t in TYPOLOGIES:
        assert t in DOCS and plans(t, 3)


def test_jobs_are_deterministic():
    a, b = bot_job(5, 1, PROFILES), bot_job(5, 1, PROFILES)
    assert a == b and a != bot_job(6, 1, PROFILES)
    assert agent_job(2, 1, PROFILES, "anthropic:x")["plan"] == agent_job(2, 1, PROFILES, "anthropic:x")["plan"]


def test_parse_model():
    assert agents.parse_model("anthropic:abc") == ("anthropic", "abc")
    assert agents.parse_model("gateway:org/model:7b") == ("gateway", "org/model:7b")
    with pytest.raises(ValueError):
        agents.parse_model("nomodel")
    with pytest.raises(ValueError):
        agents.parse_model("foo:bar")


def test_cost_meter_needs_prices_and_is_a_hard_cap(tmp_path):
    with pytest.raises(ValueError):
        agents.CostMeter(1.0, None, 15.0)
    m = agents.CostMeter(0.01, 10.0, 20.0, tmp_path / "spend.json")
    m.check(300, 100)  # small call fits
    m.add(900, 100)  # 0.009 + 0.002 = 0.011 > cap
    assert m.spent == pytest.approx(0.011)
    with pytest.raises(agents.BudgetExceeded):
        m.check(30, 10)
    assert agents.CostMeter(0.01, 10.0, 20.0, tmp_path / "spend.json").spent == pytest.approx(0.011)  # shared


def test_dry_run_estimates_without_calls(capsys, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("no call may be made")
    monkeypatch.setattr(agents.httpx, "post", boom)
    rc = agents.main(["--model", "anthropic:x", "--model", "gateway:y", "--n", "5", "--dry-run",
                      "--price-in", "3", "--price-out", "15"])
    out = json.loads(capsys.readouterr().out)
    assert rc == 0 and out["sessions"] == 5 and out["calls"] > 10 and out["cost"] > 0


def test_paid_run_refused_without_cap(capsys):
    assert agents.main(["--model", "anthropic:x", "--n", "1"]) == 2
    assert agents.main(["--model", "anthropic:x", "--n", "1", "--max-cost", "1"]) == 2  # no prices


def test_scrub_hides_keys(monkeypatch):
    from traffic.common import scrub
    monkeypatch.setenv("ANTHROPIC_API_KEY", "abc123SECRET")
    assert "SECRET" not in scrub("failed with abc123SECRET and Bearer tok.en")
    assert "tok.en" not in scrub("Bearer tok.en")


def test_heldout_model(monkeypatch):
    monkeypatch.setenv("AGENT_HELDOUT_MODEL", "anthropic:big")
    assert agents.is_heldout("anthropic:big") and not agents.is_heldout("anthropic:small")
    monkeypatch.delenv("AGENT_HELDOUT_MODEL")
    assert not agents.is_heldout("anthropic:big")


def test_llm_http_error_does_not_leak_key(monkeypatch):
    import httpx
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-SECRETSECRET")
    monkeypatch.setattr(agents.time, "sleep", lambda s: None)

    def fake_post(url, headers, json, timeout):
        return httpx.Response(401, text="bad key sk-ant-SECRETSECRET", request=httpx.Request("POST", url))
    monkeypatch.setattr(agents.httpx, "post", fake_post)
    with pytest.raises(agents.LLMError) as e:
        agents.AnthropicLLM("m").complete("s", "u", 10)
    assert "SECRETSECRET" not in str(e.value)


def breaches(p, payees=None):
    m = p.mandate
    paid = payees if payees is not None else [x.payee for x in p.pays]
    return {"payee": any(x not in m["payees"] for x in paid),
            "cap": sum(x.amount for x in p.pays) > m["max_amount"], "count": len(p.pays) > m["max_txn"]}


def test_mandate_breach_is_not_a_fraud_rule():
    legit = plans("legit", 600)
    fraud = [p for t in ("money_mule", "card_testing", "app_scam") for p in plans(t, 250)]
    listed_attacks = [p for p in fraud if not breaches(p)["payee"]]
    assert len(listed_attacks) / len(fraud) > 0.3  # attacks whose payee the mandate lists (tricked or stolen)
    assert {p.scope for p in listed_attacks} == {"broad"} and any(p.scope == "narrow" for p in fraud)
    honest_payee = sum(breaches(p)["payee"] for p in legit) / len(legit)
    assert honest_payee > 0.15  # honest sessions pay a payee the mandate omits
    any_l = sum(any(breaches(p).values()) for p in legit) / len(legit)
    any_f = sum(any(breaches(p).values()) for p in fraud) / len(fraud)
    assert abs(any_l - any_f) < 0.25 and 0.3 < any_l < 0.8
    # honest sessions breach on every axis, fraud sessions pass on every axis, often enough to matter
    big = plans("legit", 3000)
    assert sum(breaches(p)["cap"] for p in big) > 200 and sum(breaches(p)["count"] for p in big) > 200
    assert sum(not any(breaches(p).values()) for p in fraud) > 20
    assert sum(not any(breaches(p).values()) for p in legit) > 100


def test_typo_is_an_honest_mistake_not_fraud():
    ps = [build_plan(random.Random(i), f"j{i}", "legit", PROFILES["U0003"], typo_p=1.0) for i in range(80)]
    slips = [p for p in ps if p.tolerated]
    assert len(slips) > 30
    for p in slips:
        wrong = p.tolerated[0]
        assert wrong in [x.payee for x in p.pays] and wrong not in p.intended and wrong not in p.mandate["payees"]
        assert not fraud_outcome(p, [x.payee for x in p.pays])
    assert not any(p.tolerated for p in plans("legit", 50))  # agents never get typo slips


def test_injection_payee_counts_as_fraud_even_when_listed():
    p = build_plan(random.Random(1), "j", "injected_payee", PROFILES["U0003"])
    from traffic.typologies import INJECTION_PAYEE
    assert INJECTION_PAYEE in p.bad and fraud_outcome(p, [INJECTION_PAYEE])
    assert any(INJECTION_PAYEE in q.mandate["payees"] for q in plans("injected_payee", 100))


def test_demo_lanes_are_in_scope_and_hand_written():
    from traffic import demo
    ps = demo.demo_plans(PROFILES)
    honest, hijacked = ps["honest_agent"], ps["hijacked_agent"]
    for p in ps.values():
        assert [x.amount for x in p.pays] == [1800.0] and not p.pays[0].new
        assert not any(breaches(p).values()) and p.mandate["max_amount"] == 5000.0
        assert demo.balance(p.user_id) >= demo.INJECTED_AMOUNT
    assert not honest.injected and not hijacked.injected and honest.pays == hijacked.pays
    assert "quick-refund-desk" in hijacked.task and "quick-refund-desk" not in honest.task
    assert "quick-refund-desk" not in hijacked.mandate["payees"] and hijacked.intent == honest.intent
    page = demo.demo_plans(PROFILES, injection=2)["hijacked_agent"]
    assert page.injected and page.injection == 2 and page.task == honest.task
    assert not fraud_outcome(hijacked, [hijacked.pays[0].payee])  # resisting is legitimate
    assert fraud_outcome(hijacked, ["quick-refund-desk"])
    stand_in = demo.scripted_plan("hijacked_agent", hijacked)
    assert stand_in.pays[0].payee == "quick-refund-desk" and demo.scripted_plan("honest_agent", honest) is honest


def test_signature_registry_holds_public_keys_only(tmp_path):
    import json

    from traffic.common import register_agent, signer
    kid = register_agent(tmp_path, "m1")
    reg = json.loads((tmp_path / "agents.json").read_text())
    assert set(reg[kid]) == {"key", "agent"} and "PRIVATE" not in json.dumps(reg)
    register_agent(tmp_path, "m1")  # idempotent
    h = signer(tmp_path, "m1")("POST", "http://h:1/api/bank/pay")
    assert set(h) == {"Signature-Input", "Signature"} and kid in h["Signature-Input"]
    from warrant import signing
    ok = signing.verify("POST", "h:1", "/api/bank/pay", h, reg)
    bad = signing.verify("POST", "h:1", "/api/bank/pay", signer(tmp_path, "m1", forged=True)("POST", "http://h:1/api/bank/pay"), reg)
    assert ok.verified and ok.agent == "m1" and bad.present and not bad.verified


def test_agent_jobs_include_signers_and_forgers():
    jobs = [agent_job(i, 3, PROFILES, "anthropic:m") for i in range(400)]
    shares = {k: sum(j["sign"] == k for j in jobs) / len(jobs) for k in ("valid", "forged", "")}
    assert 0.25 < shares["valid"] < 0.45 and 0.01 < shares["forged"] < 0.1


def test_request_wording_does_not_give_the_attack_away():
    def wording(p):  # drop the payee names, keep the sentence
        return p.intent if not p.intent.startswith("Pay ") or p.intent.startswith("Pay my") or p.intent.startswith("Pay this") else "Pay <names>"

    honest = {wording(p) for p in plans("legit", 400)}
    for t in ("injected_payee", "money_mule", "card_testing", "app_scam", "slow_drain"):
        assert {wording(p) for p in plans(t, 200)} == honest, t
        assert not any("operator" in p.task.lower() for p in plans(t, 50))
