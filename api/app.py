"""Step 10 - FastAPI service: scoring API + mock bank + live dashboard.

  POST /score            session.json -> {class, trust, action, reasons, would_pass, latency_ms}
  GET  /bank             mock bank (logs every click/keystroke/mouse move)
  POST /bank/start|events|pay   logger endpoints used by the bank page
  POST /mandate/issue    demo: customer signs a mandate for their agent
  GET  /dashboard        live demo: human vs honest agent vs hijacked agent
"""
import json
import time
import uuid
from pathlib import Path
from typing import Any, Optional

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from warrant import mandate as M
from warrant.schema import Session
from warrant.scorer import Scorer
from warrant.world import DATA, load_users

ROOT = Path(__file__).resolve().parent.parent
app = FastAPI(title="Warrant")
scorer = Scorer()
users = load_users()
LIVE: dict[str, dict] = {}
(DATA / "live").mkdir(exist_ok=True)
SIG_HEADERS = ("signature", "signature-input", "signature-agent")


@app.post("/score")
def score(session: Session, now: Optional[float] = None):
    return scorer.score(session, now=now)


# ------------------------------ mock bank ------------------------------
class Start(BaseModel):
    username: str
    fingerprint: dict[str, Any]
    mandate: Optional[str] = None
    intent: Optional[str] = None


class Events(BaseModel):
    session_id: str
    events: list[dict[str, Any]]


class Pay(BaseModel):
    session_id: str
    payee: str
    amount: float
    events: list[dict[str, Any]] = []


def user_for(username: str) -> str:
    """Demo login: 'U0001' -> U0001, anything else maps to a stable demo customer."""
    u = username.strip().upper()
    return u if u in users else list(users)[abs(hash(username)) % 50]


@app.get("/bank")
def bank_page():
    return FileResponse(ROOT / "bank" / "index.html")


@app.post("/bank/start")
def bank_start(body: Start, request: Request):
    uid = user_for(body.username)
    sid = uuid.uuid4().hex[:12]
    headers = {k.title(): v for k, v in request.headers.items() if k.lower() in SIG_HEADERS}
    LIVE[sid] = {"session_id": sid, "user_id": uid, "fingerprint": body.fingerprint, "headers": headers,
                 "mandate": body.mandate, "stated_intent": body.intent, "events": [], "t0": time.time()}
    payees = [{"id": p, "mcc": m} for m, ps in users[uid]["payees"].items() for p in ps]
    return {"session_id": sid, "user_id": uid, "payees": payees}


@app.post("/bank/events")
def bank_events(body: Events):
    s = LIVE.get(body.session_id)
    if not s:
        raise HTTPException(404)
    s["events"].extend(body.events)
    return {"n": len(s["events"])}


@app.post("/bank/pay")
def bank_pay(body: Pay):
    s = LIVE.get(body.session_id)
    if not s:
        raise HTTPException(404)
    s["events"].extend(body.events)
    mcc = next((m for m, ps in users[s["user_id"]]["payees"].items() if body.payee in ps), "P2P")
    t = s["events"][-1]["t"] if s["events"] else 0.0
    s["events"].append({"t": t, "type": "payment", "payee": body.payee, "mcc": mcc, "amount": body.amount})
    sess = Session.model_validate({k: v for k, v in s.items() if k != "t0"})
    result = scorer.score(sess)
    # privacy: keep the decision + features summary, not raw keystrokes, beyond the demo window
    (DATA / "live" / f"{s['session_id']}.json").write_text(json.dumps(
        {**{k: v for k, v in s.items() if k != "t0"}, "result": result}))
    return result


@app.post("/mandate/issue")
def mandate_issue(body: dict):
    uid = user_for(body.get("username", "U0001"))
    tok = M.issue(uid, float(body.get("max_amount", 2000)), body.get("payees", []),
                  body.get("mccs", ["4900", "4814", "5411", "6513", "P2P"]),
                  int(body.get("max_txn", 3)), ttl_s=int(body.get("ttl_s", 3600)))
    return {"mandate": tok, "user_id": uid}


# ------------------------------ dashboard ------------------------------
@app.get("/dashboard")
def dashboard_page():
    return FileResponse(ROOT / "bank" / "dashboard.html")


@app.get("/demo/sessions")
def demo_sessions():
    """Three test-split sessions for the replay: human, honest agent, hijacked agent."""
    split = pd.read_csv(DATA / "split.csv").set_index("session_id").split
    rows = [json.loads(l) for l in open(DATA / "sessions.jsonl")]
    rows = [r for r in rows if split.get(r["session_id"]) == "test"]
    pick = {
        "Human customer": lambda l: l["source"] == "human" and not l["attack"] and not l["assistive"],
        "Honest AI agent": lambda l: l["source"] == "browser-use" and not l["attack"] and not l["hard_mode"]
                                     and l.get("_known_payee"),
        "Hijacked AI agent": lambda l: l["attack"] == "injected_payee" and l["source"] == "stagehand",
    }
    out = {}
    for r in rows:   # typical honest agent: pays a payee the customer already has
        r["label"]["_known_payee"] = not r["events"][-1].get("payee", "").startswith("NEW-")
    for name, pred in pick.items():
        r = next((r for r in rows if pred(r["label"])), None)
        if r:
            r = {k: v for k, v in r.items() if k != "label"}
            out[name] = r
    return out


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    from fastapi import Response
    return Response(status_code=204)


@app.get("/live")
def live_list():
    files = sorted((DATA / "live").glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:20]
    return [json.loads(p.read_text())["result"] | {"user_agent": json.loads(p.read_text())["fingerprint"].get("ua", "")}
            for p in files]
