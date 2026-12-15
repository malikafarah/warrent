"""SQLAlchemy 2 engine + session. Postgres in production, SQLite fallback for local runs and tests."""
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

_url = settings.db_url
engine = create_engine(_url, pool_pre_ping=True,
                       connect_args={"check_same_thread": False} if _url.startswith("sqlite") else {})
SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db


def init_db() -> None:
    """Dev convenience. Production uses `alembic upgrade head` (see docker compose)."""
    from . import models  # noqa: F401  (register tables)
    Base.metadata.create_all(engine)
