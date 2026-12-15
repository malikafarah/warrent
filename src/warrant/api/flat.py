"""Turn the brief's flat score body into a Session."""
from datetime import datetime
from typing import Any

from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from warrant.contract import Client, Event, Session

FLAT_KEYS = ("event_type", "timestamp")
CLIENT_KEYS = tuple(Client.model_fields)
EVENT_KEYS = tuple(Event.model_fields)


def bad(loc: tuple, msg: str) -> RequestValidationError:
    return RequestValidationError([{"type": "value_error", "loc": ("body", *loc), "msg": msg}])


def millis(v: Any, loc: tuple) -> float:
    """Epoch seconds (1e9 to 1e11) become milliseconds; other numbers are taken as milliseconds already."""
    try:
        if isinstance(v, str):
            try:
                v = float(v)
            except ValueError:
                return datetime.fromisoformat(v).timestamp() * 1000
        if isinstance(v, bool) or not isinstance(v, int | float):
            raise TypeError
        return v * 1000 if 1e9 <= v < 1e11 else float(v)
    except (ValueError, TypeError, OverflowError):
        raise bad(loc, "timestamp must be a number or an ISO 8601 string") from None


def is_flat(body: dict) -> bool:
    ev = body.get("events")
    return isinstance(ev, list) and any(isinstance(e, dict) and any(k in e for k in FLAT_KEYS) for e in ev)


def to_session(body: dict) -> Session:
    if not is_flat(body):
        try:
            return Session.model_validate({**body, "signature": {}})
        except ValidationError as e:
            raise RequestValidationError(e.errors(include_url=False, include_context=False, include_input=False)) from e
    events, client = [], dict(body.get("client") or {}) if isinstance(body.get("client"), dict) else {}
    ids = {"session_id": body.get("session_id"), "user_id": body.get("user_id")}
    for i, e in enumerate(body["events"]):
        if not isinstance(e, dict):
            raise bad(("events", i), "event must be an object")
        for k, have in ids.items():
            if e.get(k) is not None and have not in (None, e[k]):
                raise bad(("events", i, k), f"{k} differs between events")
            ids[k] = have if have is not None else e.get(k)
        for k in CLIENT_KEYS:
            if e.get(k) is not None:
                client.setdefault(k, e[k])
        if isinstance(e.get("client"), dict):
            for k, v in e["client"].items():
                client.setdefault(k, v)
        ev = {k: e[k] for k in EVENT_KEYS if k in e and k not in ("ts", "type")}
        ev["type"] = e.get("event_type", e.get("type"))
        ev["ts"] = millis(e.get("timestamp", e.get("ts")), ("events", i, "timestamp"))
        events.append(ev)
    try:
        return Session.model_validate({**ids, "client": client, "mandate": body.get("mandate"),
                                       "intent": body.get("intent"), "events": events})
    except ValidationError as e:
        raise RequestValidationError(e.errors(include_url=False, include_context=False, include_input=False)) from e
