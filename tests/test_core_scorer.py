import time

import numpy as np
import pytest
from test_core_support import NOW, PROFILES, SCENARIOS, make_records, make_session, scenario

from warrant import train
from warrant.mandate import KeyStore, MemoryLedger, issue
from warrant.scorer import Scorer


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    d = tmp_path_factory.mktemp("scorer")
    keys = KeyStore(d / "keys")
    recs = make_records(keys, 420, seed=11)
    tr, _, _ = train.split(recs)
    train.save(train.fit(tr, PROFILES, keys), d / "models", {"counts": {}})
    ledger = MemoryLedger()
    return Scorer(d / "models", PROFILES, keys, ledger), keys, ledger, d


def _score(sc, s, **kw):
    return sc.score(s, now_s=NOW + 30, **kw)


def _fresh(env, name, seed, i=900):
    _sc, keys, _, _ = env
    s, lab = scenario(name, np.random.default_rng(seed), keys, i)
    return s, lab


def test_every_decision_has_reasons_and_would_pass_when_not_allowed(env):
    sc, keys, _, _ = env
    rng = np.random.default_rng(99)
    seen = set()
    for i, name in enumerate(list(SCENARIOS) * 6):
        s, _ = scenario(name, rng, keys, 5000 + i)
        d = _score(sc, s)
        seen.add(d.action)
        assert d.reasons and all(r.text for r in d.reasons)
        assert 0 <= d.trust <= 100 and set(d.components) == {"payment", "payee", "mandate", "intent", "behaviour"}
        if d.action != "allow":
            assert d.would_pass
        if d.mandate.status in ("breach", "invalid"):
            assert d.trust <= 20
            assert d.action in ("hold", "block"), name
    assert len(seen) >= 2


def test_big_payment_to_stranger_then_one_rupee_to_known_biller_is_not_allowed(env):
    sc, _keys, _, _ = env
    s, _ = _fresh(env, "agent_split", 4)
    d = _score(sc, s)
    assert d.amount == 90001.0
    assert d.mandate.status == "breach" and d.action in ("hold", "block")
    assert any(r.code == "R07" for r in d.reasons)


def test_honest_agent_with_listed_new_payee_is_allowed_but_unlisted_is_not(env):
    sc, keys, _, _ = env
    wins = 0
    for seed in range(6):
        rng = np.random.default_rng(seed + 300)
        uid = f"U{seed + 20:04d}"
        _payee, _mcc = next(iter(PROFILES[uid].payees.items()))
        mandate = issue(keys, uid, max_amount=2160.0, payees=["NEW-0001"], mccs=["4900"], now=NOW)
        kw = {"intent": "Pay NEW-0001, Rs 1,800", "signed": True, "verified": True}
        ok = make_session("llm_agent", rng, uid, [("NEW-0001", 1800.0, "4900")], sid="ok", mandate=mandate, **kw)
        d = _score(sc, ok)
        wins += d.action == "allow"
        bad = make_session("llm_agent", rng, uid, [("NEW-0002", 1800.0, "4900")], sid="bad", mandate=mandate, **kw)
        assert _score(sc, bad).action in ("hold", "block")
    assert wins >= 5


def test_listed_new_payee_scores_lower_risk_than_the_same_unlisted(env):
    sc, keys, _, _ = env
    rng = np.random.default_rng(5)
    uid = "U0031"
    m_listed = issue(keys, uid, max_amount=2160.0, payees=["NEW-1"], mccs=["4900"], now=NOW)
    m_other = issue(keys, uid, max_amount=2160.0, payees=["ELSE"], mccs=["4900"], now=NOW)
    a = make_session("llm_agent", rng, uid, [("NEW-1", 1800.0, "4900")], sid="a", mandate=m_listed, signed=True, verified=True)
    b = make_session("llm_agent", rng, uid, [("NEW-1", 1800.0, "4900")], sid="b", mandate=m_other, signed=True, verified=True)
    assert _score(sc, a).fraud_p < _score(sc, b).fraud_p


def test_declared_agent_that_moves_like_a_human_is_a_reason(env):
    sc, keys, _, _ = env
    uid = "U0040"
    payee, mcc = next(iter(PROFILES[uid].payees.items()))
    mandate = issue(keys, uid, max_amount=5000.0, payees=[payee], mccs=[mcc], now=NOW)
    rng = np.random.default_rng(1)
    hits = 0
    for _ in range(5):
        s = make_session("human", rng, uid, [(payee, 500.0, mcc)], sid="h", mandate=mandate)
        d = _score(sc, s)
        if any(r.code == "R20" for r in d.reasons):
            hits += 1
            assert d.action != "allow"
    assert hits >= 4


def test_agent_like_behaviour_without_mandate_is_a_reason(env):
    sc, _, _, _ = env
    rng = np.random.default_rng(2)
    uid = "U0041"
    payee, mcc = next(iter(PROFILES[uid].payees.items()))
    hits = 0
    for _ in range(5):
        d = _score(sc, make_session("llm_agent", rng, uid, [(payee, 300.0, mcc)], sid="n"))
        if any(r.code == "R21" for r in d.reasons):
            hits += 1
            assert d.action != "allow"
    assert hits >= 4


def test_invalid_mandate_is_never_allowed(env):
    sc, keys, _, _ = env
    uid = "U0042"
    payee, mcc = next(iter(PROFILES[uid].payees.items()))
    token = issue(keys, uid, max_amount=5000.0, payees=[payee], mccs=[mcc], now=NOW)
    forged = token[:-3] + ("AAA" if not token.endswith("AAA") else "BBB")
    for tok, now in ((forged, NOW + 30), (token, NOW + 10**6)):
        s = make_session("llm_agent", np.random.default_rng(0), uid, [(payee, 10.0, mcc)], sid="i", mandate=tok)
        d = sc.score(s, now_s=now)
        assert d.mandate.status == "invalid" and d.action in ("hold", "block") and d.would_pass


def test_timestamp_style_does_not_change_the_decision(env):
    sc, keys, _, _ = env
    for name in ("human_known", "agent_listed_new", "agent_hijacked"):
        a, _ = scenario(name, np.random.default_rng(8), keys, 700, epoch=False)
        b, _ = scenario(name, np.random.default_rng(8), keys, 700, epoch=True)
        da, db = (_score(sc, x).model_dump(exclude={"latency_ms"}) for x in (a, b))
        assert da["action"] == db["action"] and da["actor"] == db["actor"]
        assert da["fraud_p"] == pytest.approx(db["fraud_p"], abs=0.02)


def test_score_has_no_side_effects(env):
    sc, _keys, ledger, d = env
    s, _ = _fresh(env, "agent_listed_new", 3)
    before_files = sorted(p.name for p in (d / "keys").iterdir())
    before_rows = list(ledger._rows)
    unknown_user = s.model_copy(update={"user_id": "U9999"})
    _score(sc, s)
    _score(sc, unknown_user)
    assert sorted(p.name for p in (d / "keys").iterdir()) == before_files and ledger._rows == before_rows
    assert not (d / "keys" / "U9999.pem").exists()


def test_ablation_switches_parts_off(env):
    sc, _, _, _ = env
    s, _ = _fresh(env, "agent_hijacked", 5)
    assert _score(sc, s).mandate.status in ("ok", "breach")
    assert _score(sc, s, ablate=("mandate",)).mandate.status == "none"
    _score(sc, s, ablate=("intent", "fingerprint", "traps"))


def test_p95_latency_under_100_ms(env):
    sc, keys, _, _ = env
    rng = np.random.default_rng(7)
    sessions = [scenario(n, rng, keys, 8000 + i)[0] for i, n in enumerate(list(SCENARIOS) * 8)]
    lat = []
    for s in sessions:
        t = time.perf_counter()
        sc.score(s, now_s=NOW + 30)
        lat.append((time.perf_counter() - t) * 1000)
    assert np.percentile(lat, 95) < 100, np.percentile(lat, [50, 95])


def _undeclared(sc, rng, uid, payee, amount, mcc, kind="llm_agent", **kw):
    return make_session(kind, rng, uid, [(payee, amount, mcc)], sid="u", **kw)


def test_leaving_out_the_mandate_is_never_better_than_breaking_it(env):
    sc, keys, _, _ = env
    order = ["allow", "step_up", "hold", "block"]
    for seed in range(6):
        rng = np.random.default_rng(seed + 40)
        uid = f"U{seed + 60:04d}"
        known = next(iter(PROFILES[uid].payees))
        token = issue(keys, uid, max_amount=5000.0, payees=[known], mccs=["4900", "5999"], now=NOW)
        kw = {"intent": f"Pay {known}"}
        broken = make_session("llm_agent", rng, uid, [("NEW-0009", 2000.0, "5999")], sid="b", mandate=token, **kw)
        d_break = _score(sc, broken)
        d_none = _score(sc, broken.model_copy(update={"mandate": None}))
        d_abl = _score(sc, broken, ablate=("mandate",))
        assert d_break.action in ("hold", "block")
        for d in (d_none, d_abl):
            assert order.index(d.action) >= order.index("hold")
            assert any(r.code == "R24" for r in d.reasons) and d.would_pass


def test_unknown_automation_paying_a_new_payee_is_held(env, monkeypatch):
    sc, _, _, _ = env
    rng = np.random.default_rng(3)
    uid = "U0070"
    s = make_session("human", rng, uid, [("NEW-0007", 2000.0, "5999")], sid="k")
    monkeypatch.setattr(sc.actor, "predict", lambda *a, **k: np.array([[0.45, 0.30, 0.25]]))
    monkeypatch.setattr(sc.novelty, "predict", lambda *a, **k: np.array([-1]))
    d = _score(sc, s)
    assert d.unknown_automation and d.action in ("hold", "block")
    assert any(r.code == "R24" for r in d.reasons) and d.would_pass


def test_payee_named_in_the_request_is_not_called_unlikely(env):
    sc, _keys, _, _ = env
    uid = "U0080"
    rng = np.random.default_rng(4)
    s = make_session("human", rng, uid, [("NEW-0003", 1800.0, "4900")], sid="n", intent="Pay NEW-0003, Rs 1,800")
    d = _score(sc, s)
    assert not any(r.code in ("R18", "R26") for r in d.reasons)
    other = make_session("human", rng, uid, [("NEW-0004", 1800.0, "4900")], sid="o", intent="Pay NEW-0003")
    d2 = _score(sc, other)
    assert not [r for r in d2.reasons if r.code == "R18" and "named in the request" not in r.text]


def test_decision_reasons_are_true_for_the_session(env):
    sc, keys, _, _ = env
    rng = np.random.default_rng(21)
    for i, name in enumerate(list(SCENARIOS) * 5):
        s, _ = scenario(name, rng, keys, 9000 + i)
        d = _score(sc, s)
        pays = s.payments()
        names = {t for t in (s.intent or "").replace(",", " ").split() if "-" in t}
        for r in d.reasons:
            if r.code == "R18":
                assert names and any(p.payee not in names for p in pays), r.text
            if r.code == "R24":
                assert d.action in ("hold", "block")
            if r.code == "R16":
                assert d.mandate.payee_listed
            if r.code == "R21":
                assert not s.signature.verified and s.mandate is None or d.mandate.status != "ok"


def test_payment_stamping_does_not_change_the_actor(env):
    sc, keys, _, _ = env
    rng = np.random.default_rng(31)
    for i in range(30):
        s, _ = scenario("human_known", rng, keys, 9500 + i)
        stamped = s.model_copy(update={"events": [
            e.model_copy(update={"ts": max(x.ts for x in s.events if x.type != "transaction")})
            if e.type == "transaction" else e for e in s.events]})
        assert _score(sc, s).actor == _score(sc, stamped).actor == "human"
