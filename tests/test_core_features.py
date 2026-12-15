import numpy as np
import pytest
from test_core_support import NOW, PROFILES, make_session

from warrant.contract import MandateResult, Profile
from warrant.features import FRAUD_BEHAVIOUR, behaviour, risk
from warrant.intent import IntentFit
from warrant.mandate import KeyStore, MemoryLedger, check, issue

FIT = IntentFit(PROFILES)
UID = "U0007"


def _sess(kind="llm_agent", epoch=False, seed=1, pays=None, **kw):
    pays = pays or [("NEWPAYEE", 1800.0, "4900")]
    return make_session(kind, np.random.default_rng(seed), UID, pays, sid="s1", epoch=epoch, **kw)


@pytest.mark.parametrize("kind", ["human", "scripted_bot", "llm_agent"])
def test_epoch_and_relative_timestamps_give_the_same_features(kind):
    a, b = _sess(kind, epoch=False), _sess(kind, epoch=True)
    fa, fb = behaviour(a), behaviour(b)
    assert fa.keys() == fb.keys()
    for k in fa:
        assert fa[k] == pytest.approx(fb[k], rel=1e-2, abs=1e-3), k
    ma = MandateResult()
    assert risk(a, PROFILES[UID], ma, FIT) == pytest.approx(risk(b, PROFILES[UID], ma, FIT), rel=1e-6)


def test_features_are_finite_and_session_with_one_event_works():
    from warrant.contract import Event, Session
    s = Session(session_id="x", user_id=UID, events=[Event(ts=5, type="page_view", path="/home")])
    assert all(np.isfinite(v) for v in behaviour(s).values())
    assert all(np.isfinite(v) for v in risk(s, PROFILES[UID], MandateResult(), FIT).values())


def test_no_count_or_cap_ratio_in_fraud_features():
    s = _sess()
    names = set(risk(s, PROFILES[UID], MandateResult(), FIT)) | set(FRAUD_BEHAVIOUR)
    for bad in ("click", "page", "cap_use", "ratio", "n_events", "move"):
        assert not [n for n in names if bad in n and n != "probe_ratio"], bad
    assert set(FRAUD_BEHAVIOUR) <= set(behaviour(s))


def test_cap_does_not_change_fraud_features(tmp_path):
    keys, rows = KeyStore(tmp_path), []
    for cap in (1900.0, 9000.0):
        token = issue(keys, UID, max_amount=cap, payees=["NEWPAYEE"], mccs=["4900"], now=NOW)
        s = _sess(mandate=token)
        m = check(s, keys, MemoryLedger(), NOW + 10)
        assert m.status == "ok"
        rows.append(risk(s, PROFILES[UID], m, FIT))
    assert rows[0] == rows[1]


def test_new_listed_payee_differs_from_new_unlisted(tmp_path):
    keys = KeyStore(tmp_path)
    token = issue(keys, UID, max_amount=2500, payees=["NEWPAYEE"], mccs=["4900"], now=NOW)
    s = _sess(mandate=token)
    listed = risk(s, PROFILES[UID], check(s, keys, MemoryLedger(), NOW + 1), FIT)
    unlisted = risk(_sess(), PROFILES[UID], MandateResult(), FIT)
    assert listed["new_listed_share"] == 1 and listed["new_unlisted_share"] == 0
    assert unlisted["new_listed_share"] == 0 and unlisted["new_unlisted_share"] == 1


def test_payee_novelty_is_recomputed_from_the_profile_not_the_client_claim():
    prof = PROFILES[UID]
    known = next(iter(prof.payees))
    s = _sess(pays=[(known, 100.0, prof.payees[known])])
    for e in s.events:
        if e.type == "transaction":
            e.new_payee = True
    assert risk(s, prof, MandateResult(), FIT)["new_payee_share"] == 0
    assert risk(s, Profile(user_id=UID, payees={}, history=[]), MandateResult(), FIT)["new_payee_share"] == 1


def test_every_payment_counts_in_risk_features():
    prof = PROFILES[UID]
    known = next(iter(prof.payees))
    s = _sess(pays=[("STRANGER", 90000.0, "5999"), (known, 1.0, prof.payees[known])])
    r = risk(s, prof, MandateResult(), FIT)
    assert r["new_payee_share"] == 0.5 and r["max_log"] > 11 and r["n_payments_log"] > 1


def test_intent_fit_prefers_the_expected_payee_and_category():
    prof = PROFILES[UID]
    payee = next(p for p, m in prof.payees.items() if m == "4900")
    from warrant.contract import Event
    ask = f"Pay {payee}, Rs 1,800"
    good = FIT.score(prof, ask, Event(ts=0, type="transaction", payee=payee, amount=1800.0, mcc="4900"))
    bad = FIT.score(prof, ask, Event(ts=0, type="transaction", payee="ext-0abc1234", amount=90000.0, mcc="5999"))
    assert good["llr"] > bad["llr"] + 3 and good["named"] == 1 and bad["named"] == 0
    assert good["payee"] > 0 and good["mcc"] > 0 and good["amount"] > 0
    assert bad["payee"] < 0 and bad["mcc"] < 0 and bad["amount"] < 0 and bad["over"] == 1


def test_intent_without_named_payees_falls_back_to_history():
    prof = PROFILES[UID]
    from warrant.contract import Event
    known = next(iter(prof.payees))
    a = FIT.score(prof, "Pay household bills", Event(ts=0, type="transaction", payee=known, amount=500.0))
    b = FIT.score(prof, "Pay household bills", Event(ts=0, type="transaction", payee="ext-0abc1234", amount=500.0))
    assert a["named"] == b["named"] == -1 and a["payee"] > 0 > b["payee"]


def test_risk_has_intent_features_for_named_and_unnamed():
    prof = PROFILES[UID]
    s = _sess(pays=[("ext-0abc1234", 1800.0, "5999")], intent="Pay 4900-U0007-0")
    r = risk(s, prof, MandateResult(), FIT)
    assert r["intent_unnamed_share"] == 1 and r["intent_mcc_min"] < 0


def test_moving_the_payment_stamp_changes_no_feature():
    prof = PROFILES[UID]
    pays = [("NEWPAYEE", 1800.0, "4900"), ("NEWPAYEE", 300.0, "4900")]
    base = _sess("human", pays=pays)
    ev = sorted(base.events, key=lambda e: e.ts)
    idx = [i for i, e in enumerate(ev) if e.type == "transaction"]
    ref = (behaviour(base), risk(base, prof, MandateResult(), FIT))
    for frac in (0.0, 0.3, 0.99):
        moved = list(ev)
        for i in idx:
            click, nxt = moved[i - 1], next((e for e in moved[i + 1:] if e.type != "transaction"), None)
            hi = nxt.ts if nxt else click.ts + 1000
            moved[i] = moved[i].model_copy(update={"ts": click.ts + frac * (hi - click.ts)})
        got = (behaviour(base.model_copy(update={"events": moved})),
               risk(base.model_copy(update={"events": moved}), prof, MandateResult(), FIT))
        assert got[0] == pytest.approx(ref[0]) and got[1] == pytest.approx(ref[1]), frac


def test_coached_pause_is_the_gap_between_user_events_since_the_last_payment():
    quiet = behaviour(_sess("human"))["coached_pause"]
    slow = behaviour(_sess("human", pause=45.0))["coached_pause"]
    assert slow > np.log1p(40) > quiet

