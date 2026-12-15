"""Warrant API. Run: uvicorn api.main:app --port 8000   (OpenAPI docs at /docs)

Layers: routers (HTTP) -> warrant.* (scoring core, pure Python) -> db/stores (Postgres, Redis).
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from warrant.scorer import Scorer
from warrant.world import DATA, load_users

from .config import settings
from .db import init_db
from .routers import bank, decisions, demo, health, mandates, score
from .stores import replay


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    (DATA / "live").mkdir(exist_ok=True)
    app.state.users = load_users()
    app.state.scorer = Scorer(replay=replay)      # warms up the models: first request is as fast as the rest
    yield


app = FastAPI(title="Warrant: Know Your Agent", version="1.0.0", lifespan=lifespan,
              description="Detect AI agents, score their trust, and decide: allow / step-up / hold / block.")
app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_methods=["*"], allow_headers=["*"])
app.add_middleware(GZipMiddleware, minimum_size=1024)

for r in (score.router, bank.router, mandates.router, decisions.router, demo.router, health.router):
    app.include_router(r, prefix="/api")
app.include_router(score.router)        # unprefixed /score, as named in the brief
