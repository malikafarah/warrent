import hmac
import secrets
import time
import zlib
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from warrant.contract import ID, PAYEE, Client, Decision, Event, Profile, Session

from .. import scoring, sigs
from ..deps import Ctx, get_bank_scorer, get_ctx, get_profiles
from ..sessions import SessionFull, State

router = APIRouter(prefix="/bank", tags=["bank"])


class Volunteer(BaseModel):
    pid: str = Field(pattern=ID, description="pseudonymous id, never a name")
    consent: bool
    assistive: bool = False


class StartIn(BaseModel):
    user_id: str = Field(pattern=ID)
    client: Client = Field(default_factory=Client)
    mandate: str | None = Field(None, max_length=8192)
    intent: str | None = Field(None, max_length=2000)
    volunteer: Volunteer | None = None
    automation: bool = Field(False, description="declares a bot or agent run, so it may be recorded")
    scenario: Literal["human", "honest_agent", "hijacked_agent"] | None = Field(
        None, description="label for the demo dashboard; echoed on decision rows, never given to the scorer")


class EventsIn(BaseModel):
    session_id: str = Field(max_length=128)
    events: list[Event] = Field(max_length=5000)


class PayIn(EventsIn):
    payee: str = Field(pattern=PAYEE)
    amount: float = Field(gt=0, allow_inf_nan=False)
    events: list[Event] = Field(default_factory=list, max_length=5000)


class StepUpIn(BaseModel):
    session_id: str = Field(max_length=128)
    code: str = Field(max_length=16)


def unknown() -> HTTPException:
    return HTTPException(404, "unknown or expired session")


def present(p: Profile) -> dict:
    """Demo display data. The profile carries only payees and history."""
    return {"user_id": p.user_id, "name": f"Customer {p.user_id}",
            "balance": 20_000 + zlib.crc32(p.user_id.encode()) % 80_000,
            "payees": [{"id": k, "name": k.replace("_", " ").replace("-", " ").title(), "mcc": v}
                       for k, v in p.payees.items()]}


def build(st: State, events: list[Event], signature) -> Session:
    return Session(session_id=st.session_id, user_id=st.user_id, client=st.client, signature=signature,
                   mandate=st.mandate, intent=st.intent, events=events)


@router.post("/session")
def start(body: StartIn, request: Request, ctx: Annotated[Ctx, Depends(get_ctx)],
          profiles: Annotated[dict[str, Profile], Depends(get_profiles)]):
    profile = profiles.get(body.user_id)
    if profile is None:
        raise HTTPException(404, "unknown user")
    st = ctx.sessions.create(
        user_id=body.user_id, client=body.client, mandate=body.mandate, intent=body.intent,
        signature=sigs.check(request, ctx.settings.agents_file), user_agent=body.client.user_agent, scenario=body.scenario,
        automation=body.automation,
        volunteer=body.volunteer.model_dump() if body.volunteer else None)
    return {"session_id": st.session_id, "profile": present(profile)}


def no_payments(events: list[Event]) -> None:
    if any(e.type == "transaction" for e in events):
        raise HTTPException(422, "payments are recorded by the bank, not sent as events")


def append(ctx: Ctx, sid: str, events: list[Event]) -> int:
    try:
        n = ctx.sessions.append(sid, events)
    except SessionFull:
        raise HTTPException(422, f"a session holds at most {ctx.settings.max_events} events") from None
    if n is None:
        raise unknown()
    return n


@router.post("/events")
def events(body: EventsIn, ctx: Annotated[Ctx, Depends(get_ctx)]):
    no_payments(body.events)
    return {"count": append(ctx, body.session_id, body.events)}


@router.post("/pay", response_model=Decision, response_model_by_alias=True)
def pay(body: PayIn, request: Request, ctx: Annotated[Ctx, Depends(get_ctx)],
        scorer: Annotated[Any, Depends(get_bank_scorer)], profiles: Annotated[dict[str, Profile], Depends(get_profiles)]):
    """Scores the whole session so far. Only `allow` moves money and uses the mandate."""
    no_payments(body.events)
    st = ctx.sessions.get(body.session_id)
    if st is None:
        raise unknown()
    if getattr(scorer, "recording", False) and not ctx.collector.allowed(st.volunteer, st.automation):
        raise HTTPException(403, "this session is not recorded: it needs volunteer consent or automation=true")
    saved = profiles[st.user_id].payees if st.user_id in profiles else {}
    mcc = saved.get(body.payee, "P2P")
    last = max((e.ts for e in [*ctx.sessions.snapshot(st.session_id), *body.events]), default=0.0)
    tx = Event(ts=last, type="transaction", payee=body.payee, amount=body.amount, mcc=mcc, new_payee=body.payee not in saved)
    append(ctx, st.session_id, [*body.events, tx])
    sig = sigs.check(request, ctx.settings.agents_file)
    now = time.time()
    with ctx.money():
        session = build(st, ctx.sessions.snapshot(st.session_id), sig if sig.present else st.signature)
        decision = scoring.run(scorer, session, now)
        st.pending_step_up, st.attempts = decision.action == "step_up", 0
        st.code = f"{secrets.randbelow(10**6):06d}" if st.pending_step_up else None
        st.code_expires, st.step_payee, st.step_amount = now + ctx.settings.step_up_ttl_s, body.payee, body.amount
        if decision.action == "allow":
            scoring.record_use(ctx.ledger, st, session, decision, now)
        out = scoring.row(decision, st.user_id, st.user_agent, st.scenario)
        withdrawn = ctx.collector.withdrawn(st.volunteer, st.created)
        scored = not getattr(scorer, "recording", False) and not withdrawn
        if scored:
            ctx.db.save_decision(out, st.volunteer["pid"] if st.volunteer else None)
    if not withdrawn:
        ctx.collector.save(session, st.volunteer, out, automation=st.automation, started=st.created)
    if scored:
        ctx.broker.publish(out)
    return decision


@router.post("/step-up")
def step_up(body: StepUpIn, ctx: Annotated[Ctx, Depends(get_ctx)], scorer: Annotated[Any, Depends(get_bank_scorer)]):
    """Pays after a correct code, if a fresh check still allows or steps up (never after a breach)."""
    st = ctx.sessions.get(body.session_id)
    if st is None:
        raise unknown()
    now = time.time()
    with ctx.money():
        if not st.pending_step_up:
            raise HTTPException(409, "this session has no step-up pending")
        if not st.code or now > st.code_expires:
            st.pending_step_up, st.code = False, None
            return {"paid": False}
        if not hmac.compare_digest(body.code.encode(), st.code.encode()):
            st.attempts += 1
            if st.attempts >= ctx.settings.step_up_attempts:
                st.pending_step_up, st.code = False, None
            return {"paid": False}
        st.pending_step_up, st.code = False, None
        session = build(st, ctx.sessions.snapshot(st.session_id), st.signature)
        decision = scoring.run(scorer, session, now)
        paid = decision.action in ("allow", "step_up")
        if paid:
            scoring.record_use(ctx.ledger, st, session, decision, now)
    return {"paid": paid}
