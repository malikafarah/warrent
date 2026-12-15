"""Step 2 - signed mandates (Ed25519 JWT) and the hard-rule check.

A mandate is the customer's digital permission slip for an agent:
max amount per payment, allowed payees, allowed merchant categories (MCC),
how many payments in a time window, expiry, and a unique id (jti).
"""
import json
import os
import time
import uuid
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

KEY_DIR = Path(__file__).resolve().parent.parent / "models" / "keys"


def customer_keys(user_id: str):
    """Demo key store: one Ed25519 key pair per customer (a real bank keeps only the public key)."""
    KEY_DIR.mkdir(parents=True, exist_ok=True)
    p = KEY_DIR / f"{user_id}.pem"
    if p.exists():
        priv = serialization.load_pem_private_key(p.read_bytes(), password=None)
    else:
        priv = Ed25519PrivateKey.generate()
        p.write_bytes(priv.private_bytes(serialization.Encoding.PEM,
                                         serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
    return priv, priv.public_key()


def issue(user_id, max_amount, payees, mccs, max_txn=5, window_s=86400, ttl_s=86400, now=None):
    now = now if now is not None else time.time()
    priv, _ = customer_keys(user_id)
    claims = {"sub": user_id, "max_amount": max_amount, "payees": payees, "mccs": mccs,
              "max_txn": max_txn, "window_s": window_s, "iat": int(now), "exp": int(now + ttl_s),
              "jti": uuid.uuid4().hex}
    return jwt.encode(claims, priv, algorithm="EdDSA")


class MandateChecker:
    """Checks every payment in a session against the mandate. Pure rules, no model."""

    def __init__(self, replay=None):
        """replay: optional shared store with .claim(jti, session_id) -> owning session id (Redis in production)."""
        self.replay = replay
        self.seen_jti: dict[str, str] = {}   # in-process fallback: jti -> session_id that first used it

    def check(self, session, now=None):
        """Returns (claims or None, reasons, would_pass). Empty reasons = within mandate."""
        if not session.mandate:
            return None, [], []
        now = now if now is not None else time.time()
        _, pub = customer_keys(session.user_id)
        reasons, would_pass = [], []
        try:
            m = jwt.decode(session.mandate, pub, algorithms=["EdDSA"],
                           options={"verify_exp": False})
        except jwt.InvalidTokenError:
            return None, ["R04 mandate signature invalid"], ["a mandate signed by this customer"]
        if m.get("sub") != session.user_id:
            reasons.append("R04 mandate belongs to another customer")
        if m["exp"] < now:
            reasons.append("R05 mandate expired")
            would_pass.append("a mandate that has not expired")
        first = (self.replay.claim(m["jti"], session.session_id) if self.replay
                 else self.seen_jti.setdefault(m["jti"], session.session_id))
        if first != session.session_id:
            reasons.append("R10 mandate already used in another session (replay)")
        pays = session.payments()
        for i, p in enumerate(pays):
            if p.amount is not None and p.amount > m["max_amount"]:
                reasons.append(f"R06 amount ₹{p.amount:,.0f} over mandate cap")
                would_pass.append(f"allowed if the amount is ₹{m['max_amount']:,.0f} or less")
            if p.payee not in m["payees"]:
                reasons.append(f"R07 payee {p.payee} not in mandate")
                would_pass.append("allowed if the payee is one of: " + ", ".join(m["payees"]))
            if p.mcc not in m["mccs"]:
                reasons.append(f"R08 merchant category {p.mcc} not in mandate")
                would_pass.append("allowed if the merchant category is one of: " + ", ".join(m["mccs"]))
            in_window = [q for q in pays[: i + 1] if p.t - q.t <= m["window_s"]]
            if len(in_window) > m["max_txn"]:
                reasons.append(f"R09 more than {m['max_txn']} payments in the mandate window")
                would_pass.append(f"allowed if no more than {m['max_txn']} payments are made in the window")
        return m, sorted(set(reasons)), sorted(set(would_pass))
