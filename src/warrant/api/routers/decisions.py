import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from warrant.contract import Action, ActorClass

from ..deps import Ctx, get_ctx

router = APIRouter(tags=["decisions"])


@router.get("/decisions")
def list_decisions(ctx: Annotated[Ctx, Depends(get_ctx)], limit: Annotated[int, Query(ge=1, le=200)] = 25,
                   cursor: int | None = None, action: Action | None = None, actor: ActorClass | None = None):
    items, nxt = ctx.db.list_decisions(limit, cursor, action, actor)
    return {"items": items, "next_cursor": nxt}


@router.get("/decisions/{session_id}")
def one(session_id: str, ctx: Annotated[Ctx, Depends(get_ctx)]):
    row = ctx.db.get_decision(session_id)
    if row is None:
        raise HTTPException(404, "no decision for this session")
    return row


@router.get("/stats")
async def stats(ctx: Annotated[Ctx, Depends(get_ctx)]):
    return await asyncio.to_thread(ctx.db.stats)


@router.get("/stream")
async def stream(ctx: Annotated[Ctx, Depends(get_ctx)]):
    return StreamingResponse(ctx.broker.stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
