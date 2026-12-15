import pytest

from warrant.contract import Profile
from warrant.intent import intent_mcc, named_payees

P = Profile(user_id="U0001", payees={"landlord": "6513"}, history=[])


@pytest.mark.parametrize("text, names", [
    ("Pay solar-co@upi Rs 1,800.", {"solar-co@upi"}),
    ("Pay landlord and ext-9db2455e", {"landlord", "ext-9db2455e"}),
    ("Pay landlord, ext-1a and others", set()),
    ("Pay my bill", set()),
])
def test_named_payees(text, names):
    assert named_payees(text, P) == names


def test_keywords_match_whole_word_starts():
    assert intent_mcc("pay the rent") == "6513"
    assert intent_mcc("pay from my current account") is None
