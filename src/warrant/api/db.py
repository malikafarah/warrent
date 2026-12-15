"""SQLite (WAL) storage: decisions and the mandate-use ledger. Raw events are never stored here."""
import json
import sqlite3
import statistics
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS decisions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id TEXT NOT NULL UNIQUE,
  created_at REAL NOT NULL,
  user_id TEXT NOT NULL,
  user_agent TEXT NOT NULL,
  action TEXT NOT NULL,
  actor TEXT NOT NULL,
  latency_ms REAL NOT NULL,
  body TEXT NOT NULL,
  pid TEXT
);
CREATE INDEX IF NOT EXISTS decisions_action ON decisions(action);
CREATE INDEX IF NOT EXISTS decisions_actor ON decisions(actor);
CREATE TABLE IF NOT EXISTS ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  jti TEXT NOT NULL,
  session_id TEXT NOT NULL,
  n INTEGER NOT NULL,
  at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ledger_jti ON ledger(jti, at);
"""


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.conn() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript(SCHEMA)
            if "pid" not in {r["name"] for r in c.execute("PRAGMA table_info(decisions)")}:
                c.execute("ALTER TABLE decisions ADD COLUMN pid TEXT")
            c.execute("CREATE INDEX IF NOT EXISTS decisions_pid ON decisions(pid)")

    @contextmanager
    def conn(self) -> Iterator[sqlite3.Connection]:
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA synchronous=NORMAL")
        try:
            with c:
                yield c
        finally:
            c.close()

    def save_decision(self, row: dict, pid: str | None = None) -> None:
        with self.conn() as c:
            c.execute(
                "INSERT INTO decisions(session_id, created_at, user_id, user_agent, action, actor, latency_ms, body, pid)"
                " VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(session_id) DO UPDATE SET created_at=excluded.created_at,"
                " action=excluded.action, actor=excluded.actor, latency_ms=excluded.latency_ms, body=excluded.body, pid=excluded.pid",
                (row["session_id"], row["created_at"], row["user_id"], row["user_agent"], row["action"],
                 row["class"], row["latency_ms"], json.dumps(row), pid),
            )

    def delete_volunteer(self, pid: str) -> int:
        with self.conn() as c:
            return c.execute("DELETE FROM decisions WHERE pid=?", (pid,)).rowcount

    def get_decision(self, session_id: str) -> dict | None:
        with self.conn() as c:
            r = c.execute("SELECT body FROM decisions WHERE session_id=?", (session_id,)).fetchone()
        return json.loads(r["body"]) if r else None

    def list_decisions(self, limit: int, cursor: int | None, action: str | None, actor: str | None):
        where, args = [], []
        for col, val in (("action", action), ("actor", actor)):
            if val:
                where.append(f"{col}=?")
                args.append(val)
        if cursor is not None:
            where.append("id<?")
            args.append(cursor)
        sql = "SELECT id, body FROM decisions" + (" WHERE " + " AND ".join(where) if where else "")
        with self.conn() as c:
            rows = c.execute(sql + " ORDER BY id DESC LIMIT ?", (*args, limit + 1)).fetchall()
        more = len(rows) > limit
        rows = rows[:limit]
        return [json.loads(r["body"]) for r in rows], (rows[-1]["id"] if more and rows else None)

    def stats(self) -> dict:
        with self.conn() as c:
            by_action = {r[0]: r[1] for r in c.execute("SELECT action, COUNT(*) FROM decisions GROUP BY action")}
            by_class = {r[0]: r[1] for r in c.execute("SELECT actor, COUNT(*) FROM decisions GROUP BY actor")}
            lat = sorted(r[0] for r in c.execute("SELECT latency_ms FROM decisions"))
        q = statistics.quantiles(lat, n=100, method="inclusive") if len(lat) > 1 else lat * 99
        return {"total": sum(by_action.values()), "by_action": by_action, "by_class": by_class,
                "p50_ms": q[49] if q else None, "p95_ms": q[94] if q else None}


exclude_session: ContextVar[str | None] = ContextVar("exclude_session", default=None)


class SqliteLedger:
    """Mandate use shared across sessions. The session being scored is left out of `count`:
    the scorer already counts its payments from the events."""

    def __init__(self, db: Database):
        self.db = db

    def count(self, jti: str, since_s: float) -> int:
        with self.db.conn() as c:
            r = c.execute("SELECT COALESCE(SUM(n),0) FROM ledger WHERE jti=? AND at>=? AND session_id IS NOT ?",
                          (jti, since_s, exclude_session.get())).fetchone()
        return int(r[0])

    def record(self, jti: str, session_id: str, n: int, now_s: float) -> None:
        with self.db.conn() as c:
            c.execute("INSERT INTO ledger(jti, session_id, n, at) VALUES(?,?,?,?)", (jti, session_id, n, now_s))


