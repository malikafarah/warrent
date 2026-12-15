"""Intent fit: how plausible a payment is given what the customer asked for and their own history.

The request is free text. It can name payees (their ids), state an amount (Rs 1,800), or describe a kind
of payment (keywords). A payment to a payee the request names is a good fit; one to any other payee is not.
Log-likelihood ratios: negative means unlikely.
"""
import math
import re
from collections import Counter, defaultdict

from .contract import Event, Profile

KEYWORDS = {"electric": "4900", "power": "4900", "mobile": "4814", "recharge": "4814",
            "grocer": "5411", "rent": "6513", "family": "P2P", "send money": "P2P"}
_TOKEN = re.compile(r"[A-Za-z0-9][\w.-]*@\w+|[A-Za-z0-9][\w-]*")  # UPI address or id
_AMOUNT = re.compile(r"(?:rs\.?|inr|₹)\s*([\d,]+(?:\.\d+)?)", re.IGNORECASE)


def intent_mcc(text: str | None) -> str | None:
    t = (text or "").lower()
    return next((m for k, m in KEYWORDS.items() if re.search(rf"\b{k}", t)), None)


def named_payees(text: str | None, profile: Profile) -> set[str]:
    """Payee-like tokens in the request: saved payee ids, UPI addresses, or ids with a hyphen and a digit.

    Empty when the request says there are others, because then the list is not complete."""
    if re.search(r"\band others\b", text or "", re.IGNORECASE):
        return set()
    return {t for t in _TOKEN.findall(text or "") if t in profile.payees or "@" in t or ("-" in t and any(c.isdigit() for c in t))}


def stated_amount(text: str | None) -> float | None:
    m = _AMOUNT.search(text or "")
    return float(m.group(1).replace(",", "")) if m else None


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
        """Parts and their sum `llr`, plus `named` (1 payee named in the request, 0 another payee named,
        -1 no payee named) and `over` (1 if the amount exceeds the one stated in the request)."""
        counts = Counter(h[0] for h in profile.history)
        n = sum(counts.values())
        mcc = payment.mcc or profile.payees.get(payment.payee or "")
        names = named_payees(intent, profile)
        named = -1.0 if not names else float(payment.payee in names)
        if names:
            payee = 3.0 if named else -3.0
        else:
            seen = max(counts.get(payment.payee, 0), int(payment.payee in profile.payees))
            payee = max(-4.0, min(4.0, math.log((seen + 0.02) / (n + 1) / 0.02)))
        wanted = {profile.payees[t] for t in names if t in profile.payees} | {intent_mcc(intent)} - {None}
        mcc_llr = 0.0 if not wanted or mcc is None else (math.log(0.9 / 0.2) if mcc in wanted else math.log(0.1 / 0.8))
        amount, over = 0.0, 0.0
        stated = stated_amount(intent)
        if payment.amount is not None and stated:
            ratio = payment.amount / stated
            over = float(ratio > 1.01)
            amount = max(-6.0, -1.0 - 4 * math.log(ratio)) if over else (1.0 if ratio >= 0.99 else 0.5)
        elif payment.amount is not None:
            mu, sd = self.stats.get(mcc or "", (math.log(2000), 1.0))
            z = (math.log1p(payment.amount) - mu) / sd
            amount = max(-6.0, 0.5 - 0.5 * z * z)
        return {"payee": payee, "mcc": mcc_llr, "amount": amount, "llr": payee + mcc_llr + amount,
                "named": named, "over": over}
