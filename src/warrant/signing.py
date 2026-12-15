"""RFC 9421 HTTP message signatures with Ed25519 (the Web Bot Auth profile).

Covers @method, @authority and @path. `verify` checks the signature, the covered components, the
algorithm and the freshness of `created`/`expires`.
"""
import base64
import re
import time
from collections.abc import Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .contract import Signature

COMPONENTS = ("@method", "@authority", "@path")
TAG = "web-bot-auth"
MAX_AGE_S = 600
_INPUT = re.compile(r"^\s*([A-Za-z][\w*-]*)=\(([^)]*)\)(.*)$", re.DOTALL)
_PARAM = re.compile(r';\s*([a-z]+)=("([^"]*)"|[^;\s]+)')


def _params(keyid: str, created: int, expires: int, tag: str) -> str:
    items = " ".join(f'"{c}"' for c in COMPONENTS)
    return f'({items});created={created};expires={expires};keyid="{keyid}";alg="ed25519";tag="{tag}"'


def _base(method: str, authority: str, path: str, params: str) -> bytes:
    lines = [f'"@method": {method.upper()}', f'"@authority": {authority.lower()}', f'"@path": {path}',
             f'"@signature-params": {params}']
    return "\n".join(lines).encode()


def sign(method: str, authority: str, path: str, key: Ed25519PrivateKey, keyid: str, *,
         created: float | None = None, ttl_s: int = 300, tag: str = TAG, label: str = "sig1") -> dict[str, str]:
    created_i = int(time.time() if created is None else created)
    params = _params(keyid, created_i, created_i + ttl_s, tag)
    sig = base64.b64encode(key.sign(_base(method, authority, path, params))).decode()
    return {"Signature-Input": f"{label}={params}", "Signature": f"{label}=:{sig}:"}


def _public(entry) -> tuple[Ed25519PublicKey | None, str | None]:
    """Directory entry: a public key, raw 32 bytes, base64 text, or {"key": ..., "agent": name}."""
    agent = None
    if isinstance(entry, Mapping):
        agent, entry = entry.get("agent"), entry.get("key")
    try:
        if isinstance(entry, Ed25519PublicKey):
            return entry, agent
        if isinstance(entry, str):
            entry = base64.urlsafe_b64decode(entry + "=" * (-len(entry) % 4))
        if isinstance(entry, bytes):
            return Ed25519PublicKey.from_public_bytes(entry), agent
    except ValueError:
        pass
    return None, agent


def verify(method: str, authority: str, path: str, headers: Mapping[str, str],
           directory: Mapping[str, object], *, now_s: float | None = None) -> Signature:
    h = {k.lower(): v for k, v in headers.items()}
    raw_input, raw_sig = h.get("signature-input"), h.get("signature")
    if not raw_input or not raw_sig:
        return Signature()
    out = Signature(present=True)
    m = _INPUT.match(raw_input)
    if not m:
        return out
    label, covered, rest = m.groups()
    comps = re.findall(r'"([^"]+)"', covered)
    if set(comps) != set(COMPONENTS) or len(comps) != len(COMPONENTS):
        return out
    params = {k: (q if q else v) for k, v, q in _PARAM.findall(rest)}
    sm = re.search(rf"(?:^|,)\s*{re.escape(label)}=:([A-Za-z0-9+/=]+):", raw_sig)
    keyid = params.get("keyid")
    if not sm or not keyid or params.get("alg", "ed25519") != "ed25519" or keyid not in directory:
        return out
    try:
        created = int(params["created"])
        expires = int(params["expires"]) if "expires" in params else None
        sig = base64.b64decode(sm.group(1), validate=True)
    except (KeyError, ValueError):
        return out
    now = time.time() if now_s is None else now_s
    if created > now + 60 or now - created > MAX_AGE_S or (expires is not None and now > expires):
        return out
    key, agent = _public(directory[keyid])
    if key is None:
        return out
    signed = _base(method, authority, path, f"({covered}){rest}")
    try:
        key.verify(sig, signed)
    except InvalidSignature:
        return out
    return Signature(present=True, verified=True, agent=agent or keyid)
