from warrant.contract import Event, Session
from warrant.mandate import KeyStore, MemoryLedger, check, issue

NOW = 1_750_000_000


def session(token, mcc):
    return Session(session_id="s1", user_id="U0001", mandate=token,
                   events=[Event(ts=0, type="transaction", payee="P1", mcc=mcc, amount=100)])


def token(keys):
    return issue(keys, "U0001", max_amount=500, payees=["P1"], mccs=["4900"], now=NOW)


def test_mandate_checks_with_only_the_public_key(tmp_path):
    keys = KeyStore(tmp_path)
    tok = token(keys)
    (tmp_path / "U0001.pem").unlink()
    assert check(session(tok, "4900"), keys, MemoryLedger(), NOW + 1).status == "ok"


def test_missing_merchant_category_is_a_breach(tmp_path):
    keys = KeyStore(tmp_path)
    result = check(session(token(keys), None), keys, MemoryLedger(), NOW + 1)
    assert [v.code for v in result.violations] == ["R08"]
