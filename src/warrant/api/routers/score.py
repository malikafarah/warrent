import time
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Request

from warrant.contract import Decision

from .. import flat, scoring, sigs
from ..deps import Ctx, get_ctx, get_scorer

router = APIRouter(tags=["score"])


@router.post("/score", response_model=Decision, response_model_by_alias=True)
def score(request: Request, body: Annotated[dict[str, Any], Body()],
          ctx: Annotated[Ctx, Depends(get_ctx)], scorer: Annotated[Any, Depends(get_scorer)]):
    """Score one session. Nothing is stored and no mandate use is recorded.

    Accepts a full `Session`, or the brief's flat form `{"events": [...]}` where every event carries
    `session_id`, `user_id`, `timestamp`, `event_type` and optionally the client fields.

    Flat mapping: `event_type` -> `type`; `timestamp` -> `ts` in ms (ISO 8601, epoch seconds, or ms);
    event fields named like `Event` fields are kept, other keys are dropped; `Client` fields
    (`user_agent`, `webdriver`, `screen`, `viewport`, `timezone`, `plugins`, `languages`, `touch`) are read
    from a top-level `client` object or from the events (first value wins); `mandate` and `intent` are read
    from the top level. `session_id` and `user_id` may sit on the body or on the events but must agree.
    `signature` is ignored: it is set from the request's RFC 9421 headers. Invalid input is 422.
    """
    session = flat.to_session(body)
    session.signature = sigs.check(request, ctx.settings.agents_file)
    return scoring.run(scorer, session, time.time())
