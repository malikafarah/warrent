from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session as Db

from warrant import mandate as M

from ..db import get_db
from ..deps import get_users
from ..models import IssuedMandate, utcnow
from ..schemas import MandateBody, MandateOut

import datetime as dt

router = APIRouter(prefix="/mandates", tags=["mandates"])


def user_for(users: dict, username: str) -> str:
    """Demo login: 'U0001' -> U0001; anything else maps to a stable demo customer."""
    u = username.strip().upper()
    if u in users:
        return u
    import zlib
    return list(users)[zlib.crc32(username.encode()) % 50]


@router.post("", response_model=MandateOut)
def issue(body: MandateBody, db: Db = Depends(get_db), users: dict = Depends(get_users)):
    """The customer signs a mandate (Ed25519 JWT) for their agent."""
    uid = user_for(users, body.username)
    tok = M.issue(uid, body.max_amount, body.payees, body.mccs, body.max_txn, ttl_s=body.ttl_s)
    import jwt
    c = jwt.decode(tok, options={"verify_signature": False})
    db.add(IssuedMandate(jti=c["jti"], user_id=uid, max_amount=body.max_amount, payees=body.payees, mccs=body.mccs,
                         max_txn=body.max_txn, expires_at=dt.datetime.fromtimestamp(c["exp"], dt.timezone.utc)))
    db.commit()
    return MandateOut(mandate=tok, user_id=uid)


@router.get("")
def recent(limit: int = 20, db: Db = Depends(get_db)):
    rows = db.scalars(select(IssuedMandate).order_by(IssuedMandate.created_at.desc()).limit(min(limit, 100))).all()
    return [{"jti": r.jti[:8], "user_id": r.user_id, "max_amount": r.max_amount, "payees": r.payees,
             "mccs": r.mccs, "max_txn": r.max_txn, "expires_at": r.expires_at} for r in rows]
