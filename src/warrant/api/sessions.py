"""Open bank sessions. Events live in memory only and vanish at expiry."""
import secrets
import threading
import time
from dataclasses import dataclass, field

from warrant.contract import Client, Event, Signature


class SessionFull(Exception):
    pass


@dataclass
class State:
    session_id: str
    user_id: str
    client: Client
    mandate: str | None
    intent: str | None
    signature: Signature
    volunteer: dict | None
    user_agent: str
    expires: float
    scenario: str | None = None
    automation: bool = False
    created: float = field(default_factory=time.time)
    events: list[Event] = field(default_factory=list)
    recorded: int = 0
    pending_step_up: bool = False
    attempts: int = 0
    code: str | None = None
    code_expires: float = 0.0
    step_payee: str = ""
    step_amount: float = 0.0


class SessionStore:
    def __init__(self, ttl_s: int, max_events: int, code_ttl_s: int = 300):
        self.ttl, self.cap, self.code_ttl = ttl_s, max_events, code_ttl_s
        self._items: dict[str, State] = {}
        self._lock = threading.Lock()

    def create(self, **kw) -> State:
        with self._lock:
            self._gc()
            sid = secrets.token_urlsafe(16)
            st = State(session_id=sid, expires=time.time() + self.ttl, **kw)
            self._items[sid] = st
            return st

    def get(self, sid: str) -> State | None:
        with self._lock:
            st = self._items.get(sid)
            if st and st.expires < time.time():
                del self._items[sid]
                return None
            return st

    def append(self, sid: str, events: list[Event]) -> int | None:
        """Number of events now held, or None for an unknown or expired session."""
        with self._lock:
            st = self._items.get(sid)
            if st is None or st.expires < time.time():
                return None
            if len(st.events) + len(events) > self.cap:
                raise SessionFull
            st.events.extend(events)
            st.expires = time.time() + self.ttl
            return len(st.events)

    def phone(self, user_id: str) -> list[dict]:
        """Live step-up codes for one customer, newest first. The only place a code is ever shown."""
        now = time.time()
        with self._lock:
            hits = [s for s in self._items.values()
                    if s.user_id == user_id and s.code and s.pending_step_up and s.code_expires > now
                    and s.expires > now]
            return [{"session_id": s.session_id, "code": s.code, "payee": s.step_payee, "amount": s.step_amount,
                     "created_at": s.code_expires - self.code_ttl} for s in sorted(hits, key=lambda s: -s.code_expires)]

    def snapshot(self, sid: str) -> list[Event]:
        with self._lock:
            st = self._items.get(sid)
            return list(st.events) if st else []

    def _gc(self) -> None:
        now = time.time()
        for k in [k for k, s in self._items.items() if s.expires < now]:
            del self._items[k]
