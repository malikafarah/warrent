from fastapi import APIRouter, Request
from sqlalchemy import text

from ..db import engine
from ..stores import sessions

router = APIRouter(tags=["health"])


@router.get("/health")
def health(request: Request):
    try:
        with engine.connect() as c:
            c.execute(text("select 1"))
        db = "ok"
    except Exception as e:
        db = f"error: {type(e).__name__}"
    cache = "redis" if sessions.r else "memory"
    return {"status": "ok" if db == "ok" else "degraded", "db": db, "cache": cache,
            "model_loaded": hasattr(request.app.state, "scorer")}
