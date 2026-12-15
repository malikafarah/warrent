"""In-process fan-out of decisions to SSE clients. Publishing is safe from worker threads."""
import asyncio
import json
from collections.abc import AsyncIterator


class Broker:
    def __init__(self) -> None:
        self._subs: set[asyncio.Queue[str]] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def publish(self, row: dict) -> None:
        if self._loop is None:
            return
        payload = json.dumps(row)
        try:
            self._loop.call_soon_threadsafe(self._put, payload)
        except RuntimeError:
            pass

    def _put(self, payload: str) -> None:
        for q in list(self._subs):
            if q.full():
                self._subs.discard(q)
            else:
                q.put_nowait(payload)

    async def stream(self, keepalive_s: float = 15) -> AsyncIterator[str]:
        q: asyncio.Queue[str] = asyncio.Queue(maxsize=200)
        self._subs.add(q)
        try:
            yield ": connected\n\n"
            while True:
                try:
                    data = await asyncio.wait_for(q.get(), keepalive_s)
                    yield f"event: decision\ndata: {data}\n\n"
                except TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            self._subs.discard(q)
