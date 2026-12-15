"""Warrant API. Run: uv run uvicorn warrant.api.main:app --port 8180"""
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .config import Settings
from .deps import Ctx
from .routers import bank, decisions, health, mandates, phone, score


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.ctx.broker.bind(asyncio.get_running_loop())
        yield

    app = FastAPI(title="Warrant", version="0.2.0", lifespan=lifespan)
    app.state.ctx = Ctx(settings)
    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])
    app.include_router(score.router)
    for r in (score.router, bank.router, mandates.router, decisions.router, health.router, phone.router):
        app.include_router(r, prefix="/api")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        dist = settings.web_dist.resolve()
        if path.startswith("api/") or path == "api" or not dist.is_dir():
            raise HTTPException(404)
        target = (dist / path).resolve()
        if target.is_dir():
            target = target / "index.html"
        if target.is_file() and target.is_relative_to(dist):
            return FileResponse(target)
        if Path(path).suffix:
            raise HTTPException(404)
        return FileResponse(dist / "index.html")

    return app


app = create_app()
