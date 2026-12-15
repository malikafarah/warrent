"""Request/response models (they become the OpenAPI schema the frontend types are generated from)."""
from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

Action = Literal["allow", "step_up", "hold", "block"]
ActorClass = Literal["human", "bot", "agent", "unknown_automation"]


class ScoreResult(BaseModel):
    """Output spec of the brief: class, trust score, action, ranked reason codes, latency."""
    session_id: str
    cls: ActorClass = Field(alias="class")
    class_probs: dict[str, float]
    novel: bool
    trust: int = Field(ge=0, le=100, description="Agent Trust Score, higher is safer")
    fraud_p: float
    action: Action
    amount: float
    thresholds: dict[str, float]
    mandate_ok: Optional[bool]
    reasons: list[str]
    would_pass: list[str]
    components: dict[str, float]
    latency_ms: float
    model_config = ConfigDict(populate_by_name=True)


class Volunteer(BaseModel):
    """A consenting person contributing a labelled human session (see /volunteer)."""
    pid: str = Field(min_length=4, max_length=32, pattern=r"^[A-Za-z0-9_-]+$", description="random pseudonymous id, no name")
    consent: bool
    assistive: bool = False   # screen reader / voice control / switch user: reported separately in the evaluation


class StartBody(BaseModel):
    username: str
    fingerprint: dict[str, Any] = {}
    mandate: Optional[str] = None
    intent: Optional[str] = None
    volunteer: Optional[Volunteer] = None


class StartResult(BaseModel):
    session_id: str
    user_id: str
    payees: list[dict[str, str]]


class EventsBody(BaseModel):
    session_id: str
    events: list[dict[str, Any]]


class PayBody(BaseModel):
    session_id: str
    payee: str
    amount: float = Field(ge=0, description="always INR; the UI converts other currencies before sending")
    events: list[dict[str, Any]] = []


class MandateBody(BaseModel):
    username: str = "U0001"
    max_amount: float = 2000
    payees: list[str] = []
    mccs: list[str] = ["4900", "4814", "5411", "6513", "P2P"]
    max_txn: int = 3
    ttl_s: int = 3600


class MandateOut(BaseModel):
    mandate: str
    user_id: str


class DecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    session_id: str
    created_at: datetime
    user_id: str
    actor_class: str
    trust: int
    action: str
    amount: float
    latency_ms: float
    mandate_ok: Optional[bool]
    reasons: list[str]


class Stats(BaseModel):
    total: int
    by_action: dict[str, int]
    by_class: dict[str, int]
    latency_p50_ms: Optional[float]
    latency_p95_ms: Optional[float]
    with_reasons_pct: Optional[float]
