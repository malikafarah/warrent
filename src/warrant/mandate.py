"""Signed mandates (Ed25519 JWT) and the hard-rule check.

A mandate lists the per-payment cap, allowed payees and merchant categories, how many payments are
allowed in a window, an expiry and a unique id (jti). The check judges every payment in the session and
counts earlier use of the same mandate through the ledger, so repeat use across sessions is fine until
the frequency limit. Nothing here writes on read.
"""
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Protocol

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .contract import ID, MandateResult, Reason, Session

_ID = re.compile(ID)
_REQUIRED = ("sub", "max_amount", "payees", "mccs", "max_txn", "window_s", "exp", "jti")


class KeyStore:
    """One Ed25519 key pair per customer: <id>.pem is private, <id>.pub is all that checking needs."""

    def __init__(self, directory):
        self.dir = Path(directory)

    def _path(self, user_id: str, suffix: str = ".pem") -> Path:
        if not isinstance(user_id, str) or not _ID.fullmatch(user_id):
            raise ValueError("invalid user id")
        return self.dir / f"{user_id}{suffix}"

    def private(self, user_id: str) -> Ed25519PrivateKey:
        """Raises KeyError if the customer has no key; never creates one."""
        p = self._path(user_id)
        if not p.is_file():
            raise KeyError(user_id)
        key = serialization.load_pem_private_key(p.read_bytes(), password=None)
        assert isinstance(key, Ed25519PrivateKey)
        return key

    def public(self, user_id: str) -> Ed25519PublicKey:
        p = self._path(user_id, ".pub")
        if not p.is_file():
            return self.private(user_id).public_key()
        key = serialization.load_pem_public_key(p.read_bytes())
        assert isinstance(key, Ed25519PublicKey)
        return key

    def create(self, user_id: str) -> Ed25519PrivateKey:
        """Explicit write: the key for this customer, generated if missing."""
        p = self._path(user_id)
        if not p.is_file():
            self.dir.mkdir(parents=True, exist_ok=True)
            key = Ed25519PrivateKey.generate()
            p.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                            serialization.NoEncryption()))
            p.chmod(0o600)
            self._path(user_id, ".pub").write_bytes(key.public_key().public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        return self.private(user_id)


class Ledger(Protocol):
    def count(self, jti: str, since_s: float) -> int: ...
    def record(self, jti: str, session_id: str, n: int, now_s: float) -> None: ...


class MemoryLedger:
    def __init__(self):
        self._rows: list[tuple[str, str, int, float]] = []
        self._lock = threading.Lock()

    def count(self, jti: str, since_s: float) -> int:
        with self._lock:
            return sum(n for j, _, n, t in self._rows if j == jti and t >= since_s)

    def record(self, jti: str, session_id: str, n: int, now_s: float) -> None:
        with self._lock:
            self._rows.append((jti, session_id, n, now_s))


def issue(keys: KeyStore, user_id: str, *, max_amount: float, payees: list[str], mccs: list[str],
          max_txn: int = 5, window_s: int = 86400, ttl_s: int = 86400, now: float | None = None) -> str:
    now = time.time() if now is None else now
    claims = {"sub": user_id, "max_amount": max_amount, "payees": list(payees), "mccs": list(mccs),
              "max_txn": max_txn, "window_s": window_s, "iat": int(now), "exp": int(now + ttl_s),
              "jti": uuid.uuid4().hex}
    return jwt.encode(claims, keys.create(user_id), algorithm="EdDSA")


def _invalid(code: str, text: str, would_pass: str) -> MandateResult:
    return MandateResult(status="invalid", violations=[Reason(code=code, text=text, weight=10.0)],
                         would_pass=[would_pass])


def _span(seconds: float) -> str:
    return f"{seconds / 3600:g} h" if seconds >= 3600 else f"{seconds / 60:g} min"


def _decode(token: str, keys: KeyStore, user_id: str) -> dict | None:
    try:
        claims = jwt.decode(token, keys.public(user_id), algorithms=["EdDSA"],
                            options={"verify_exp": False, "verify_iat": False, "verify_nbf": False})
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        return None
    ok = (all(k in claims for k in _REQUIRED) and claims["sub"] == user_id
          and isinstance(claims["payees"], list) and isinstance(claims["mccs"], list)
          and all(isinstance(claims[k], (int, float)) and not isinstance(claims[k], bool)
                  for k in ("max_amount", "max_txn", "window_s", "exp")))
    return claims if ok else None


def check(session: Session, keys: KeyStore, ledger: Ledger, now_s: float) -> MandateResult:
    if not session.mandate:
        return MandateResult()
    m = _decode(session.mandate, keys, session.user_id)
    if m is None:
        return _invalid("R04", "The mandate is not validly signed for this customer",
                        "present a mandate signed by this customer")
    if m["exp"] <= now_s:
        return _invalid("R05", "The mandate has expired", "present a mandate that has not expired")
    pays = session.payments()
    cap, payees, mccs = float(m["max_amount"]), set(m["payees"]), set(m["mccs"])
    v: list[Reason] = []
    wp: list[str] = []
    over = [p.amount for p in pays if (p.amount or 0) > cap]
    if over:
        v.append(Reason(code="R06", text=f"A payment of ₹{max(over):,.0f} is over the mandate cap of ₹{cap:,.0f}",
                        weight=10.0))
        wp.append(f"every payment is ₹{cap:,.0f} or less")
    off = sorted({p.payee or "(none)" for p in pays if p.payee not in payees})
    if off:
        v.append(Reason(code="R07", text="Payee " + ", ".join(off) + " is not in the mandate", weight=10.0))
        wp.append("every payee is one of: " + (", ".join(sorted(payees)) or "(none listed)"))
    off_mcc = sorted({p.mcc or "(missing)" for p in pays if p.mcc not in mccs})
    if off_mcc:
        v.append(Reason(code="R08", text="Merchant category " + ", ".join(off_mcc) + " is not in the mandate",
                        weight=10.0))
        wp.append("every merchant category is one of: " + (", ".join(sorted(mccs)) or "(none listed)"))
    used = ledger.count(m["jti"], now_s - m["window_s"]) + len(pays)
    if used > m["max_txn"]:
        v.append(Reason(code="R09", text=f"{used} payments in {_span(m['window_s'])} with this mandate, "
                        f"which allows {int(m['max_txn'])}", weight=10.0))
        wp.append(f"no more than {int(m['max_txn'])} payments in {_span(m['window_s'])}")
    return MandateResult(status="breach" if v else "ok", max_amount=cap, payee_listed=bool(pays) and not off,
                         violations=v, would_pass=wp)
