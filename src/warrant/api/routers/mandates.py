import hmac
import time
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from warrant.contract import ID, PAYEE, Profile

from .. import scoring
from ..deps import Ctx, get_ctx, get_keys, get_profiles

router = APIRouter(tags=["mandates"])


class MandateIn(BaseModel):
    user_id: str = Field(pattern=ID)
    max_amount: float = Field(gt=0, allow_inf_nan=False)
    payees: list[Annotated[str, Field(pattern=PAYEE)]] = Field(max_length=100)
    mccs: list[Annotated[str, Field(min_length=1, max_length=16)]] = Field(max_length=100)
    max_txn: int = Field(ge=1, le=1000)
    window_s: int = Field(ge=1, le=366 * 86400)
    ttl_s: int = Field(ge=1, le=366 * 86400)


def customer_approved(ctx: Annotated[Ctx, Depends(get_ctx)],
                      x_customer_approval: Annotated[str | None, Header()] = None) -> None:
    if not x_customer_approval or not hmac.compare_digest(x_customer_approval.encode(), ctx.approval_token.encode()):
        raise HTTPException(403, "customer approval required")


@router.post("/mandates", dependencies=[Depends(customer_approved)])
def issue(body: MandateIn, keys: Annotated[Any, Depends(get_keys)],
          profiles: Annotated[dict[str, Profile], Depends(get_profiles)]):
    from warrant.mandate import issue as issue_token
    if body.user_id not in profiles:
        raise HTTPException(404, "unknown user")
    now = time.time()
    token = issue_token(keys, body.user_id, max_amount=body.max_amount, payees=body.payees, mccs=body.mccs,
                        max_txn=body.max_txn, window_s=body.window_s, ttl_s=body.ttl_s, now=now)
    c = scoring.claims(token)
    return {"token": token, "jti": c.get("jti"), "expires_at": c.get("exp", now + body.ttl_s)}
