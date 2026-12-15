import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ..deps import Ctx, get_ctx

router = APIRouter(tags=["meta"])


@router.get("/health")
def health(ctx: Annotated[Ctx, Depends(get_ctx)]):
    return {"status": "ok", "model_loaded": ctx.model_loaded()}


@router.get("/results")
def results(ctx: Annotated[Ctx, Depends(get_ctx)]):
    path = ctx.settings.results_path
    if not path.is_file():
        raise HTTPException(404, "no results yet")
    return json.loads(path.read_text(encoding="utf-8"))
