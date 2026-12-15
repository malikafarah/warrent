import pandas as pd

from eval.specs import _unseen_attack_fraud


def test_unseen_attack_is_compared_with_every_legitimate_test_session():
    rows = [("heldout", True, True)] * 5 + [("heldout", True, False)] + [("test", False, False)] * 20 + [("test", False, True)] * 4
    d = pd.DataFrame(rows, columns=["split", "unseen_attack", "fraud_true"])
    got = _unseen_attack_fraud(d)
    assert len(got) == 25 and got.fraud_true.sum() == 5
    assert (got[~got.fraud_true].split == "test").all()  # an attempt that paid nobody is not the legitimate class
