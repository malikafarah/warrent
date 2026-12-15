"""Persisted records. Only decisions and issued mandates: raw keystroke/mouse events are NOT stored (DPDP)."""
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Decision(Base):
    __tablename__ = "decisions"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    user_id: Mapped[str] = mapped_column(String(32), index=True)
    actor_class: Mapped[str] = mapped_column(String(32))
    trust: Mapped[int] = mapped_column(Integer)
    fraud_p: Mapped[float] = mapped_column(Float)
    action: Mapped[str] = mapped_column(String(16), index=True)
    amount: Mapped[float] = mapped_column(Float)
    latency_ms: Mapped[float] = mapped_column(Float)
    mandate_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    reasons: Mapped[list] = mapped_column(JSON)
    would_pass: Mapped[list] = mapped_column(JSON)
    class_probs: Mapped[dict] = mapped_column(JSON)
    components: Mapped[dict] = mapped_column(JSON)


class IssuedMandate(Base):
    __tablename__ = "mandates"

    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    user_id: Mapped[str] = mapped_column(String(32), index=True)
    max_amount: Mapped[float] = mapped_column(Float)
    payees: Mapped[list] = mapped_column(JSON)
    mccs: Mapped[list] = mapped_column(JSON)
    max_txn: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
