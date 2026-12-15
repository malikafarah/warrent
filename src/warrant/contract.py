"""Shared types. Every module reads and writes these; change them only with docs/CONTRACT.md."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ID = r"^[A-Za-z0-9_-]{1,64}$"
PAYEE = r"^[A-Za-z0-9][A-Za-z0-9@._-]{0,63}$"  # saved payee id or UPI address
ActorClass = Literal["human", "scripted_bot", "llm_agent"]
Action = Literal["allow", "step_up", "hold", "block"]
ACTIONS: tuple[Action, ...] = ("allow", "step_up", "hold", "block")  # least to most severe
EventType = Literal[
    "page_view", "click", "keystroke", "form_submit", "api_call", "transaction",  # named in the brief
    "mouse_move", "input", "paste", "probe", "canary",  # added by us
]


class Event(BaseModel):
    ts: float = Field(ge=0, description="milliseconds: epoch or since session start; only differences are used")
    type: EventType
    path: str | None = None
    target: str | None = Field(None, description="element id, never its content")
    x: float | None = None
    y: float | None = None
    key: str | None = Field(None, description="'char' for any typed character, '*' in password fields, else the key name")
    common_pair: bool | None = Field(None, description="this and the previous character are a common letter pair")
    phase: Literal["down", "up"] | None = None
    length: int | None = Field(None, description="characters entered, never the text")
    variant: Literal["A", "B"] | None = None
    dwell_ms: float | None = None
    amount: float | None = Field(None, ge=0, allow_inf_nan=False)
    payee: str | None = None
    new_payee: bool | None = Field(None, description="client claim; recomputed from the customer profile")
    mcc: str | None = None


class Client(BaseModel):
    user_agent: str = ""
    webdriver: bool = False
    screen: tuple[int, int] = (0, 0)
    viewport: tuple[int, int] = (0, 0)
    timezone: str = ""
    plugins: int = 0
    languages: int = 0
    touch: bool = False


class Signature(BaseModel):
    """Result of checking RFC 9421 (Web Bot Auth) headers. Set by the server, never trusted from a client."""
    present: bool = False
    verified: bool = False
    agent: str | None = None


class Session(BaseModel):
    session_id: str = Field(pattern=ID)
    user_id: str = Field(pattern=ID)
    client: Client = Field(default_factory=Client)
    signature: Signature = Field(default_factory=Signature)
    mandate: str | None = None
    intent: str | None = None
    events: list[Event] = Field(min_length=1, max_length=20_000)

    def payments(self) -> list[Event]:
        return [e for e in self.events if e.type == "transaction"]


class Label(BaseModel):
    actor: ActorClass
    fraud: bool
    source: str = Field(description="volunteer, playwright, selenium, http, agent:<model>")
    origin: Literal["volunteer", "browser", "simulated"] = Field(description="how the events were produced")
    attack: str | None = None
    hard_mode: int = Field(0, ge=0, le=4)
    group: str = Field(description="person or script configuration; never split across train and test")
    assistive: bool = False
    heldout: bool = False


class Record(BaseModel):
    """One line of data/sessions.jsonl."""
    session: Session
    label: Label


class Profile(BaseModel):
    """What the bank already knows about a customer."""
    user_id: str
    payees: dict[str, str] = Field(description="saved payee id -> mcc")
    history: list[tuple[str, str, float]] = Field(description="past payments: payee, mcc, amount")


class Reason(BaseModel):
    code: str
    text: str
    weight: float = 0.0


class MandateResult(BaseModel):
    status: Literal["none", "ok", "breach", "invalid"] = "none"
    max_amount: float | None = None
    payee_listed: bool = False
    violations: list[Reason] = []
    would_pass: list[str] = []


class Decision(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    session_id: str
    actor: ActorClass = Field(alias="class")
    class_probs: dict[str, float]
    unknown_automation: bool
    trust: int = Field(ge=0, le=100)
    fraud_p: float
    action: Action
    amount: float = Field(description="total of all payments scored")
    mandate: MandateResult
    reasons: list[Reason] = Field(min_length=1)
    would_pass: list[str]
    components: dict[str, float]
    latency_ms: float
