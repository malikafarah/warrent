"""POST /score: the scoring API of the brief. One session event log in, one decision out."""
from typing import Optional

from fastapi import APIRouter, Depends

from warrant.schema import Session
from warrant.scorer import Scorer

from ..deps import get_scorer
from ..schemas import ScoreResult

router = APIRouter(tags=["score"])


@router.post("/score", response_model=ScoreResult, response_model_by_alias=True)
def score(session: Session, now: Optional[float] = None, scorer: Scorer = Depends(get_scorer)):
    return scorer.score(session, now=now)
