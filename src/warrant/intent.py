"""Intent fit: log-likelihood ratios for how plausible a payment is given what the customer asked for
and their own history. Negative means unlikely."""
import math
from collections import Counter, defaultdict

from .contract import Event, Profile

KEYWORDS = {"electric": "4900", "power": "4900", "mobile": "4814", "recharge": "4814",
            "grocer": "5411", "rent": "6513", "family": "P2P", "send money": "P2P"}


def intent_mcc(text: str | None) -> str | None:
    t = (text or "").lower()
    return next((m for k, m in KEYWORDS.items() if k in t), None)


class IntentFit:
    def __init__(self, profiles: dict[str, Profile]):
        logs: dict[str, list[float]] = defaultdict(list)
        for p in profiles.values():
            for _, mcc, amount in p.history:
                logs[mcc].append(math.log1p(amount))
        self.stats = {}
        for m, v in logs.items():
            mu = sum(v) / len(v)
            self.stats[m] = (mu, max(0.2, (sum((x - mu) ** 2 for x in v) / len(v)) ** 0.5))

    def score(self, profile: Profile, intent: str | None, payment: Event) -> dict[str, float]:
        counts = Counter(h[0] for h in profile.history)
        n = sum(counts.values())
        mcc = payment.mcc or profile.payees.get(payment.payee or "")
        seen = counts.get(payment.payee, 0)
        if payment.payee in profile.payees:
            seen = max(seen, 1)
        payee = math.log((seen + 0.02) / (n + 1) / 0.02)
        want = intent_mcc(intent)
        if want is None or mcc is None:
            mcc_llr = 0.0
        else:
            mcc_llr = math.log(0.9 / 0.2) if mcc == want else math.log(0.1 / 0.8)
        amount = 0.0
        if payment.amount is not None:
            mu, sd = self.stats.get(mcc or "", (math.log(2000), 1.0))
            z = (math.log1p(payment.amount) - mu) / sd
            amount = max(-6.0, 0.5 - 0.5 * z * z)
        payee = max(-4.0, min(4.0, payee))
        return {"payee": payee, "mcc": mcc_llr, "amount": amount, "llr": payee + mcc_llr + amount}
