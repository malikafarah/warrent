"""Mock bank backend: session start, event ingestion, payment -> score -> persist -> broadcast."""
import json
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session as Db

from warrant.schema import Session
from warrant.scorer import Scorer
from warrant.world import DATA

from ..config import settings
from ..db import get_db
from ..deps import get_scorer, get_users
from ..models import Decision
from ..schemas import EventsBody, PayBody, ScoreResult, StartBody, StartResult
from ..stores import broker, sessions
from .mandates import user_for

router = APIRouter(prefix="/bank", tags=["bank"])
SIG_HEADERS = ("signature", "signature-input", "signature-agent")


@router.post("/start", response_model=StartResult)
def start(body: StartBody, request: Request, users: dict = Depends(get_users)):
    uid = user_for(users, body.username)
    sid = uuid.uuid4().hex[:12]
    headers = {k.title(): v for k, v in request.headers.items() if k.lower() in SIG_HEADERS}
    sessions.create(sid, {"session_id": sid, "user_id": uid, "fingerprint": body.fingerprint, "headers": headers,
                          "mandate": body.mandate, "stated_intent": body.intent, "events": []})
    payees = [{"id": p, "mcc": m} for m, ps in users[uid]["payees"].items() for p in ps]
    return {"session_id": sid, "user_id": uid, "payees": payees}


@router.post("/events")
def events(body: EventsBody):
    n = sessions.append(body.session_id, body.events)
    if n is None:
        raise HTTPException(404, "unknown or expired session")
    return {"n": n}


@router.post("/pay", response_model=ScoreResult, response_model_by_alias=True)
def pay(body: PayBody, db: Db = Depends(get_db), scorer: Scorer = Depends(get_scorer), users: dict = Depends(get_users)):
    s = sessions.get(body.session_id)
    if s is None:
        raise HTTPException(404, "unknown or expired session")
    s["events"].extend(body.events)
    mcc = next((m for m, ps in users[s["user_id"]]["payees"].items() if body.payee in ps), "P2P")
    t = s["events"][-1]["t"] if s["events"] else 0.0
    s["events"].append({"t": t, "type": "payment", "payee": body.payee, "mcc": mcc, "amount": body.amount})
    result = scorer.score(Session.model_validate(s))

    # privacy: persist the decision, not the raw keystroke/mouse events
    db.merge(Decision(session_id=result["session_id"], user_id=s["user_id"], actor_class=result["class"],
                      trust=result["trust"], fraud_p=result["fraud_p"], action=result["action"], amount=result["amount"],
                      latency_ms=result["latency_ms"], mandate_ok=result["mandate_ok"], reasons=result["reasons"],
                      would_pass=result["would_pass"], class_probs=result["class_probs"], components=result["components"]))
    db.commit()
    if settings.warrant_keep_raw:       # training-data collection only; never in production
        (DATA / "live").mkdir(exist_ok=True)
        (DATA / "live" / f"{s['session_id']}.json").write_text(json.dumps({**s, "result": result}), encoding="utf-8")
    broker.publish({"type": "decision", "ts": time.time(), "user_agent": s["fingerprint"].get("ua", ""), **result})
    return result
