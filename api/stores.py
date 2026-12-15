"""State that must be shared between API workers: open sessions' events, mandate replay ids, live decision feed.

Redis when REDIS_URL is set (horizontal scaling), in-process memory otherwise (single worker, tests).
"""
import asyncio
import json
import threading
import time
from collections.abc import AsyncIterator

from .config import settings

try:
    import redis as _redis
    import redis.asyncio as _aredis
except Exception:  # pragma: no cover
    _redis = _aredis = None

CHANNEL = "warrant:decisions"


class SessionStore:
    """Open bank sessions (header + events), expiring after SESSION_TTL_S."""

    def __init__(self, url: str = "", ttl: int = 1800):
        self.ttl = ttl
        self.r = _redis.Redis.from_url(url, decode_responses=True) if url else None
        self._mem: dict[str, tuple[float, dict]] = {}
        self._lock = threading.Lock()

    def create(self, sid: str, data: dict) -> None:
        if self.r:
            self.r.set(f"sess:{sid}", json.dumps(data), ex=self.ttl)
        else:
            with self._lock:
                self._gc(); self._mem[sid] = (time.time() + self.ttl, data)

    def get(self, sid: str) -> dict | None:
        if self.r:
            raw = self.r.get(f"sess:{sid}")
            return json.loads(raw) if raw else None
        with self._lock:
            hit = self._mem.get(sid)
            return hit[1] if hit and hit[0] > time.time() else None

    def append(self, sid: str, events: list[dict]) -> int | None:
        s = self.get(sid)
        if s is None:
            return None
        s["events"].extend(events)
        if self.r:
            self.r.set(f"sess:{sid}", json.dumps(s), ex=self.ttl)
        else:
            with self._lock:
                self._mem[sid] = (time.time() + self.ttl, s)
        return len(s["events"])

    def _gc(self):
        now = time.time()
        for k in [k for k, (exp, _) in self._mem.items() if exp < now]:
            del self._mem[k]


class ReplayStore:
    """Mandate replay protection: the first session to present a jti owns it (atomic SET NX in Redis)."""

    def __init__(self, url: str = "", ttl: int = 7 * 86400):
        self.ttl = ttl
        self.r = _redis.Redis.from_url(url, decode_responses=True) if url else None
        self._mem: dict[str, str] = {}

    def claim(self, jti: str, session_id: str) -> str:
        """Returns the session id that owns this mandate (the caller's own if it was first)."""
        if self.r:
            key = f"jti:{jti}"
            self.r.set(key, session_id, nx=True, ex=self.ttl)
            return self.r.get(key)
        return self._mem.setdefault(jti, session_id)


class Broker:
    """Fan-out of finished decisions to WebSocket clients (Redis pub/sub, or in-process queues)."""

    def __init__(self, url: str = ""):
        self.url = url
        self.pub = _redis.Redis.from_url(url) if url else None
        self._subs: set[asyncio.Queue] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def publish(self, msg: dict) -> None:           # called from sync request handlers (threadpool)
        payload = json.dumps(msg, default=str)
        if self.pub:
            self.pub.publish(CHANNEL, payload)
        elif self._loop:
            for q in list(self._subs):
                self._loop.call_soon_threadsafe(q.put_nowait, payload)

    async def subscribe(self) -> AsyncIterator[str]:
        if self.url:
            r = _aredis.Redis.from_url(self.url)
            ps = r.pubsub(); await ps.subscribe(CHANNEL)
            try:
                async for m in ps.listen():
                    if m["type"] == "message":
                        yield m["data"].decode() if isinstance(m["data"], bytes) else m["data"]
            finally:
                await ps.unsubscribe(CHANNEL); await r.aclose()
        else:
            q: asyncio.Queue = asyncio.Queue(maxsize=200)
            self._subs.add(q)
            try:
                while True:
                    yield await q.get()
            finally:
                self._subs.discard(q)


sessions = SessionStore(settings.redis_url, settings.session_ttl_s)
replay = ReplayStore(settings.redis_url)
broker = Broker(settings.redis_url)
