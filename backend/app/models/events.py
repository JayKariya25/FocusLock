import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, pg_enum
from app.models.enums import CallDirection, CallOutcome, UnlockType


class Otp(Base):
    __tablename__ = "otps"
    __table_args__ = (CheckConstraint("char_length(reason) >= 20", name="reason_min_length"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code_hmac: Mapped[str] = mapped_column(String(64))  # never the code itself
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    used_at: Mapped[datetime | None]
    invalidated_at: Mapped[datetime | None]


class UnlockEvent(Base):
    """The log book: every way the phone got unlocked."""

    __tablename__ = "unlock_events"
    __table_args__ = (UniqueConstraint("user_id", "client_event_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    study_day_id: Mapped[int | None] = mapped_column(
        ForeignKey("study_days.id", ondelete="SET NULL")
    )
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"))
    type: Mapped[UnlockType] = mapped_column(pg_enum(UnlockType, "unlock_type"))
    reason: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime]
    ends_at: Mapped[datetime | None]
    otp_id: Mapped[int | None] = mapped_column(ForeignKey("otps.id", ondelete="SET NULL"))
    # Set by the phone for events it queued offline (failsafe), so re-syncs are idempotent.
    client_event_id: Mapped[uuid.UUID | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class EmergencyContact(Base):
    __tablename__ = "emergency_contacts"
    __table_args__ = (
        UniqueConstraint("user_id", "phone_e164"),
        CheckConstraint(r"phone_e164 ~ '^\+[1-9][0-9]{6,14}$'", name="phone_is_e164"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    phone_e164: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class CallEvent(Base):
    __tablename__ = "call_events"
    __table_args__ = (UniqueConstraint("user_id", "client_event_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"))
    contact_id: Mapped[int | None] = mapped_column(
        ForeignKey("emergency_contacts.id", ondelete="SET NULL")
    )
    # Raw caller id as the phone saw it; may be a short code or null for private numbers.
    phone_number: Mapped[str | None] = mapped_column(String(32))
    direction: Mapped[CallDirection] = mapped_column(pg_enum(CallDirection, "call_direction"))
    outcome: Mapped[CallOutcome] = mapped_column(pg_enum(CallOutcome, "call_outcome"))
    occurred_at: Mapped[datetime]
    client_event_id: Mapped[uuid.UUID]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
