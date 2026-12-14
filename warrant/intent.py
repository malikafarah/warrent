"""Step 5 - intent-fit: how likely is this payee / MCC / amount given the stated
intent and the customer's own history?  Returns a log-likelihood ratio
(customer+intent model vs. the whole population); negative = suspicious."""
import math
from collections import Counter, defaultdict

from .world import INTENTS

KEYWORDS = {"electric": "4900", "power": "4900", "mobile": "4814", "recharge": "4814",
            "grocer": "5411", "rent": "6513", "family": "P2P", "send money": "P2P"}


def intent_to_mcc(text):
    if not text:
        return None
    t = text.lower()
    for k, m in KEYWORDS.items():
        if k in t:
            return m
    return None


class IntentFit:
    def __init__(self, users):
        self.users = users
        self.payee_counts = {u: Counter(h["payee"] for h in d["history"]) for u, d in users.items()}
        self.amounts = defaultdict(list)
        for d in users.values():
            for h in d["history"]:
                self.amounts[h["mcc"]].append(h["amount"])
        self.pop_mcc = Counter(h["mcc"] for d in users.values() for h in d["history"])
        self.pop_total = sum(self.pop_mcc.values())
        self.amt_stats = {m: (sum(math.log(a + 1) for a in v) / len(v),
                              max(0.2, (sum((math.log(a + 1)) ** 2 for a in v) / len(v)
                                        - (sum(math.log(a + 1) for a in v) / len(v)) ** 2) ** 0.5))
                          for m, v in self.amounts.items()}

    def score(self, user_id, intent, payee, mcc, amount):
        """Return (llr, parts). Each part is a log-ratio; sum = llr."""
        hist = self.payee_counts.get(user_id, Counter())
        n = sum(hist.values()) or 1
        # payee: known to this customer?  (Laplace smoothed vs. a "new payee" base rate of 2%)
        p_payee = (hist.get(payee, 0) + 0.02) / (n + 1)
        payee_llr = math.log(p_payee / 0.02)
        # MCC: does it match the stated intent?
        want = intent_to_mcc(intent)
        if want is None:
            mcc_llr = 0.0
        else:
            p = 0.9 if mcc == want else 0.1 / max(1, len(INTENTS))
            mcc_llr = math.log(p / (self.pop_mcc.get(mcc, 1) / self.pop_total))
        # amount: z-score of log-amount within the MCC
        mu, sd = self.amt_stats.get(mcc, (math.log(2000), 1.0))
        z = (math.log(amount + 1) - mu) / sd
        amt_llr = -0.5 * z * z + 0.5   # ~0 for typical amounts, negative for odd ones
        parts = {"payee": payee_llr, "mcc": mcc_llr, "amount": amt_llr}
        return sum(parts.values()), parts
