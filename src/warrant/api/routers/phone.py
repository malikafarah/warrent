from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import StringConstraints

from warrant.contract import ID

from ..deps import Ctx, get_ctx

router = APIRouter(tags=["phone"])


@router.get("/phone/{user_id}")
def phone(user_id: Annotated[str, StringConstraints(pattern=ID)], ctx: Annotated[Ctx, Depends(get_ctx)]):
    """The mock customer phone: the only place a step-up code is shown."""
    return {"messages": ctx.sessions.phone(user_id)}
