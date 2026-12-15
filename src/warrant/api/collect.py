"""Opt-in data collection. Off unless WARRANT_COLLECT=1; volunteers only with consent."""
import fcntl
import json
import os
from contextlib import contextmanager
from pathlib import Path

from warrant.contract import Label, Record, Session
from warrant.features import without_text


@contextmanager
def locked(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_name(path.name + ".lock"), "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        yield


def group(pid: str) -> str:
    return f"volunteer-{pid}"


def rewrite(path: Path, keep) -> int:
    """Keep the lines `keep(obj)` accepts; returns how many were dropped. Caller holds the lock."""
    if not path.exists():
        return 0
    lines = path.read_text(encoding="utf-8").splitlines()
    kept = [ln for ln in lines if ln.strip() and keep(json.loads(ln))]
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(ln + "\n" for ln in kept), encoding="utf-8")
    os.replace(tmp, path)
    return len(lines) - len(kept)


class Collector:
    def __init__(self, var_dir: Path, enabled: bool):
        self.dir, self.enabled = var_dir, enabled
        self.volunteers = var_dir / "volunteers.jsonl"

    def save(self, session: Session, volunteer: dict | None, decision: dict) -> None:
        if not self.enabled:
            return
        session = without_text(session)
        if volunteer is None:
            out = self.dir / "collected" / f"{session.session_id}.json"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps({"session": session.model_dump(mode="json"), "decision": decision}),
                           encoding="utf-8")
        elif volunteer.get("consent") is True:
            label = Label(actor="human", fraud=False, source="volunteer", origin="volunteer",
                          group=group(volunteer["pid"]), assistive=bool(volunteer.get("assistive")))
            line = Record(session=session, label=label).model_dump_json()
            with locked(self.volunteers):
                rewrite(self.volunteers, lambda o: o["session"]["session_id"] != session.session_id)
                with open(self.volunteers, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
