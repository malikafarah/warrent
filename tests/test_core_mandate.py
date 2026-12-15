import jwt
import numpy as np
import pytest
from test_core_support import NOW, make_session

from warrant.mandate import KeyStore, MemoryLedger, check, issue

UID = "U0001"


def _token(keys, **kw):
    base = {"max_amount": 5000, "payees": ["BILLER-1"], "mccs": ["4900"], "max_txn": 3, "window_s": 3600, "ttl_s": 3600, "now": NOW}
    return issue(keys, UID, **{**base, **kw})


def _session(token, pays, uid=UID, sid="s1"):
    return make_session("llm_agent", np.random.default_rng(0), uid, pays, sid=sid, mandate=token)


@pytest.fixture
def keys(tmp_path):
    return KeyStore(tmp_path / "keys")


@pytest.mark.parametrize("bad", ["../evil", "a/b", "", "x" * 65, "a\n", "a b", "..", "a.pem"])
def test_bad_user_ids_rejected(keys, bad):
    for call in (keys.public, keys.private, keys.create):
        with pytest.raises(ValueError):
            call(bad)


def test_reading_never_creates_a_key(keys, tmp_path):
    s = _session("not-a-jwt", [("BILLER-1", 10.0, "4900")])
    assert check(s, keys, MemoryLedger(), NOW).status == "invalid"
    with pytest.raises(KeyError):
        keys.public(UID)
    assert not (tmp_path / "keys").exists()


def test_ok_within_scope(keys):
    r = check(_session(_token(keys), [("BILLER-1", 100.0, "4900")]), keys, MemoryLedger(), NOW + 10)
    assert r.status == "ok" and r.payee_listed and r.max_amount == 5000 and not r.violations


def test_every_payment_is_judged_not_only_the_last(keys):
    s = _session(_token(keys, max_amount=100000, mccs=["4900", "5999"]),
                 [("STRANGER", 90000.0, "5999"), ("BILLER-1", 1.0, "4900")])
    r = check(s, keys, MemoryLedger(), NOW + 10)
    assert r.status == "breach" and not r.payee_listed
    assert any(v.code == "R07" and "STRANGER" in v.text for v in r.violations)
    assert r.would_pass


def test_cap_is_checked_on_each_payment(keys):
    s = _session(_token(keys), [("BILLER-1", 9000.0, "4900"), ("BILLER-1", 1.0, "4900")])
    assert [v.code for v in check(s, keys, MemoryLedger(), NOW).violations] == ["R06"]


@pytest.mark.parametrize("mutate", ["tamper", "other_user", "expired"])
def test_invalid_mandates(keys, mutate):
    token = _token(keys)
    uid, now = UID, NOW + 10
    if mutate == "tamper":
        token = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
    elif mutate == "other_user":
        keys.create("U0002")
        uid = "U0002"
    else:
        now = NOW + 7200
    r = check(_session(token, [("BILLER-1", 10.0, "4900")], uid=uid), keys, MemoryLedger(), now)
    assert r.status == "invalid" and r.violations and r.would_pass


def test_no_mandate_is_none(keys):
    assert check(_session(None, [("X", 1.0, "4900")]), keys, MemoryLedger(), NOW).status == "none"


def test_repeat_use_across_sessions_counts_through_the_ledger(keys):
    token, ledger = _token(keys, max_txn=3), MemoryLedger()
    for i in range(3):
        s = _session(token, [("BILLER-1", 50.0, "4900")], sid=f"s{i}")
        r = check(s, keys, ledger, NOW + i)
        assert r.status == "ok", f"session {i}"
        jti = jwt.decode(token, options={"verify_signature": False})["jti"]
        ledger.record(jti, s.session_id, 1, NOW + i)
    r = check(_session(token, [("BILLER-1", 50.0, "4900")], sid="s9"), keys, ledger, NOW + 5)
    assert r.status == "breach" and [v.code for v in r.violations] == ["R09"]
    later = check(_session(token, [("BILLER-1", 50.0, "4900")], sid="s10"), keys, ledger, NOW + 3000 + 3601)
    assert later.status == "invalid"  # expired, and the window has also moved on


def test_window_forgets_old_use(keys):
    token = _token(keys, max_txn=1, window_s=100, ttl_s=10_000)
    ledger = MemoryLedger()
    jti = jwt.decode(token, options={"verify_signature": False})["jti"]
    ledger.record(jti, "old", 1, NOW)
    s = _session(token, [("BILLER-1", 5.0, "4900")])
    assert check(s, keys, ledger, NOW + 50).status == "breach"
    assert check(s, keys, ledger, NOW + 500).status == "ok"
