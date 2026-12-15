import fcntl
import os
import secrets
import threading
from contextlib import contextmanager
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request

from warrant.contract import Profile

from .broker import Broker
from .collect import Collector
from .config import Settings
from .db import Database, SqliteLedger
from .scoring import Recorder
from .sessions import SessionStore


class Ctx:
    def __init__(self, settings: Settings):
        self.settings = settings
        settings.var_dir.mkdir(parents=True, exist_ok=True)
        self.db = Database(settings.db_path)
        self.ledger = SqliteLedger(self.db)
        self.sessions = SessionStore(settings.session_ttl_s, settings.max_events, settings.step_up_ttl_s)
        self.broker = Broker()
        self.collector = Collector(settings.var_dir, settings.collect)
        self.approval_token = self._approval_token()
        self._pay = threading.Lock()
        self._build = threading.Lock()
        self._profiles: dict[str, Profile] | None = None
        self._scorer: Any = None

    def _approval_token(self) -> str:
        """Stands for the customer approving on their own device. Never logged or returned."""
        path = self.settings.approval_file
        if not path.is_file():
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w") as f:
                    f.write(secrets.token_urlsafe(32))
            except FileExistsError:
                pass
        path.chmod(0o600)
        return path.read_text(encoding="utf-8").strip()

    @contextmanager
    def money(self):
        """Serialises check-and-record of payments, across threads and across worker processes."""
        with self._pay, open(self.settings.var_dir / "money.lock", "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            yield

    def profiles(self) -> dict[str, Profile]:
        with self._build:
            if self._profiles is None:
                try:
                    from warrant.world import load_profiles
                    self._profiles = load_profiles()
                except Exception as e:
                    raise HTTPException(503, f"customer data unavailable: {e}") from e
            return self._profiles

    def scorer(self) -> Any:
        profiles = self.profiles()
        with self._build:
            if self._scorer is None:
                try:
                    from warrant.mandate import KeyStore
                    from warrant.scorer import Scorer
                    keys = KeyStore(self.settings.keys_dir)
                    self._scorer = Scorer(self.settings.model_dir, profiles, keys, self.ledger)
                except Exception as e:
                    raise HTTPException(503, f"model not trained yet (run python -m warrant.train): {e}") from e
            return self._scorer

    def model_loaded(self) -> bool:
        try:
            self.scorer()
            return True
        except HTTPException:
            return False


def get_ctx(request: Request) -> Ctx:
    return request.app.state.ctx


def get_scorer(ctx: Annotated[Ctx, Depends(get_ctx)]) -> Any:
    return ctx.scorer()


def get_bank_scorer(ctx: Annotated[Ctx, Depends(get_ctx)], request: Request) -> Any:
    """The scorer, or a recorder when collecting data before any model exists."""
    if ctx.settings.collect and not (ctx.settings.model_dir / "meta.json").is_file():
        return Recorder()
    override = request.app.dependency_overrides.get(get_scorer)
    return override() if override else ctx.scorer()


def get_profiles(ctx: Annotated[Ctx, Depends(get_ctx)]) -> dict[str, Profile]:
    return ctx.profiles()


def get_keys(ctx: Annotated[Ctx, Depends(get_ctx)]) -> Any:
    from warrant.mandate import KeyStore
    return KeyStore(ctx.settings.keys_dir)
