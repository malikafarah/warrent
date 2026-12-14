"""Step 1 - the session.json contract every part of Warrant reads."""
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class Event(BaseModel):
    t: float                      # seconds since session start
    type: str                     # page|mousemove|click|keydown|keyup|input|paste|payment|probe|canary
    path: Optional[str] = None    # page path (type=page)
    x: Optional[float] = None
    y: Optional[float] = None
    key: Optional[str] = None     # key code (never the character of a password)
    field: Optional[str] = None
    target: Optional[str] = None
    value_len: Optional[int] = None   # length of an input/paste, not its content
    payee: Optional[str] = None
    mcc: Optional[str] = None
    amount: Optional[float] = None
    variant: Optional[str] = None     # paired-page probe: "A" (plain) or "B" (heavy hidden text)


class Fingerprint(BaseModel):
    ua: str = ""
    webdriver: bool = False
    screen: list[int] = [0, 0]
    tz: str = ""
    plugins: int = 0
    languages: int = 0
    touch: bool = False


class Label(BaseModel):
    actor: Literal["human", "bot", "agent"]
    fraud: int = 0
    source: str = ""              # volunteer|selenium|playwright|http|browser-use|stagehand|skyvern|...
    attack: Optional[str] = None  # injected_payee|mule|app_scam|card_test|slow_drain|None
    hard_mode: int = 0            # 0 = off, 1..4 = evasion level
    group: str = ""               # person or script id, used for grouped splits
    assistive: bool = False       # screen reader / voice control user


class Session(BaseModel):
    session_id: str
    user_id: str
    fingerprint: Fingerprint = Field(default_factory=Fingerprint)
    headers: dict[str, str] = Field(default_factory=dict)
    mandate: Optional[str] = None        # Ed25519-signed JWT
    stated_intent: Optional[str] = None
    events: list[Event]
    label: Optional[Label] = None        # present in training data only

    def payments(self) -> list[Event]:
        return [e for e in self.events if e.type == "payment"]


def load(path) -> "Session":
    import json
    return Session.model_validate(json.load(open(path)))


def as_dict(s: Session) -> dict[str, Any]:
    return s.model_dump(exclude_none=True)
