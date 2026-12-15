import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from warrant.signing import sign, verify

KEY = Ed25519PrivateKey.generate()
DIR = {"agent-key-1": KEY.public_key()}
T = 1_780_000_000


def _headers(**kw):
    return sign("POST", "bank.example", "/api/bank/pay", KEY, "agent-key-1", created=T, **kw)


def test_valid_signature_verifies():
    s = verify("POST", "bank.example", "/api/bank/pay", _headers(), DIR, now_s=T + 5)
    assert s.present and s.verified and s.agent == "agent-key-1"


def test_directory_entry_can_name_the_agent():
    d = {"agent-key-1": {"key": KEY.public_key(), "agent": "shopper-bot"}}
    assert verify("POST", "bank.example", "/api/bank/pay", _headers(), d, now_s=T).agent == "shopper-bot"


@pytest.mark.parametrize("method,authority,path", [
    ("GET", "bank.example", "/api/bank/pay"),
    ("POST", "evil.example", "/api/bank/pay"),
    ("POST", "bank.example", "/api/bank/other"),
])
def test_signature_is_bound_to_request(method, authority, path):
    s = verify(method, authority, path, _headers(), DIR, now_s=T)
    assert s.present and not s.verified and s.agent is None


def test_wrong_key_and_unknown_keyid_fail():
    other = {"agent-key-1": Ed25519PrivateKey.generate().public_key()}
    assert not verify("POST", "bank.example", "/api/bank/pay", _headers(), other, now_s=T).verified
    assert not verify("POST", "bank.example", "/api/bank/pay", _headers(), {}, now_s=T).verified


def test_tampered_signature_fails():
    h = _headers()
    h["Signature"] = h["Signature"][:-6] + "AAAA:"[-6:]
    assert not verify("POST", "bank.example", "/api/bank/pay", h, DIR, now_s=T).verified


def test_stale_and_future_signatures_fail():
    assert not verify("POST", "bank.example", "/api/bank/pay", _headers(), DIR, now_s=T + 4000).verified
    assert not verify("POST", "bank.example", "/api/bank/pay", _headers(), DIR, now_s=T - 1000).verified


def test_missing_headers_are_not_present():
    s = verify("POST", "bank.example", "/p", {}, DIR)
    assert not s.present and not s.verified


def test_partial_coverage_is_rejected():
    h = _headers()
    h["Signature-Input"] = h["Signature-Input"].replace(' "@path"', "")
    assert not verify("POST", "bank.example", "/api/bank/pay", h, DIR, now_s=T).verified


def test_header_names_are_case_insensitive():
    h = {k.lower(): v for k, v in _headers().items()}
    assert verify("POST", "BANK.example", "/api/bank/pay", h, DIR, now_s=T).verified
