import json
from pathlib import Path

from fastapi import Request

from warrant.contract import Signature


def check(request: Request, directory_file: Path) -> Signature:
    """RFC 9421 result for this request. Nothing from the client body is ever used."""
    h = request.headers
    if "signature" not in h and "signature-input" not in h:
        return Signature()
    try:
        from warrant import signing
        directory = json.loads(directory_file.read_text(encoding="utf-8")) if directory_file.is_file() else {}
        r = signing.verify(request.method, h.get("host", ""), request.url.path, dict(h), directory)
        ok = bool(r.verified)
        return Signature(present=True, verified=ok, agent=r.agent if ok else None)
    except Exception:  # noqa: BLE001  any verifier failure means unverified
        return Signature(present=True)
