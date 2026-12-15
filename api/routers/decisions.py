"""Decision history, aggregate stats and the live WebSocket feed used by the dashboard."""
import asyncio
import statistics

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy import func, select
from sqlalchemy.orm import Session as Db

from ..db import get_db
from ..models import Decision
from ..schemas import DecisionOut, Stats
from ..stores import broker

router = APIRouter(tags=["decisions"])


@router.get("/decisions", response_model=list[DecisionOut])
def list_decisions(limit: int = 25, db: Db = Depends(get_db)):
    return db.scalars(select(Decision).order_by(Decision.created_at.desc()).limit(min(limit, 200))).all()


@router.get("/stats", response_model=Stats)
def stats(db: Db = Depends(get_db)):
    total = db.scalar(select(func.count()).select_from(Decision)) or 0
    by_action = dict(db.execute(select(Decision.action, func.count()).group_by(Decision.action)).all())
    by_class = dict(db.execute(select(Decision.actor_class, func.count()).group_by(Decision.actor_class)).all())
    recent = db.execute(select(Decision.latency_ms, Decision.reasons).order_by(Decision.created_at.desc()).limit(1000)).all()
    lat = sorted(r[0] for r in recent)
    p = lambda q: round(lat[min(len(lat) - 1, int(q * len(lat)))], 1) if lat else None
    with_r = round(100 * sum(1 for r in recent if r[1]) / len(recent), 1) if recent else None
    return Stats(total=total, by_action=by_action, by_class=by_class, latency_p50_ms=p(0.5), latency_p95_ms=p(0.95),
                 with_reasons_pct=with_r)


@router.websocket("/ws/decisions")
async def ws_decisions(ws: WebSocket):
    await ws.accept()
    broker.bind_loop(asyncio.get_running_loop())
    try:
        async for msg in broker.subscribe():
            await ws.send_text(msg)
    except (WebSocketDisconnect, asyncio.CancelledError):
        pass
