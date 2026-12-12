from datetime import date, datetime, time
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, pg_enum
from app.models.enums import RuleAction, RuleKind

# Defaults for a freshly created account. Kept in one place so the CLI, the ORM
# and the migration's server defaults agree.
SETTINGS_DEFAULTS: dict[str, Any] = {
    "timezone": "Asia/Kolkata",
    "day_reset_time": time(5, 0),
    "auto_start_time": time(8, 0),
    "late_heartbeat_grace_minutes": 15,
    "daily_target_minutes": 420,
    "max_required_minutes": 600,
    "emergency_unlock_minutes": 30,
    "otp_ttl_seconds": 300,
    "otp_max_attempts": 5,
    "otp_max_per_hour": 3,
    "failsafe_minutes": 180,
    "face_sample_seconds": 8,
    "face_presence_ratio": 0.70,
    "face_grace_seconds": 120,
    "repeat_call_window_seconds": 180,
    "repeat_call_threshold": 2,
    "payment_app_package": None,
}


def _setting(key: str, **kwargs: Any) -> Any:
    default = SETTINGS_DEFAULTS[key]
    server_default = None if default is None else (
        default.strftime("%H:%M") if isinstance(default, time) else str(default)
    )
    return mapped_column(default=default, server_default=server_default, **kwargs)


class UserSettings(Base):
    """Effective settings. Weakening edits wait in pending_settings until the next study day."""

    __tablename__ = "settings"
    __table_args__ = (
        CheckConstraint("daily_target_minutes <= max_required_minutes", name="target_within_cap"),
        CheckConstraint("failsafe_minutes BETWEEN 120 AND 180", name="failsafe_range"),
        CheckConstraint("repeat_call_threshold BETWEEN 2 AND 3", name="repeat_threshold_range"),
        CheckConstraint("late_heartbeat_grace_minutes BETWEEN 0 AND 60", name="late_grace_range"),
        CheckConstraint("face_presence_ratio > 0 AND face_presence_ratio <= 1",
                        name="face_ratio_range"),
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # Bumped whenever effective settings or rules change; devices refetch when it moves.
    config_version: Mapped[int] = mapped_column(default=1, server_default="1")

    timezone: Mapped[str] = _setting("timezone", type_=String(64))
    day_reset_time: Mapped[time] = _setting("day_reset_time")
    auto_start_time: Mapped[time] = _setting("auto_start_time")
    late_heartbeat_grace_minutes: Mapped[int] = _setting("late_heartbeat_grace_minutes")

    daily_target_minutes: Mapped[int] = _setting("daily_target_minutes")
    max_required_minutes: Mapped[int] = _setting("max_required_minutes")

    emergency_unlock_minutes: Mapped[int] = _setting("emergency_unlock_minutes")
    otp_ttl_seconds: Mapped[int] = _setting("otp_ttl_seconds")
    otp_max_attempts: Mapped[int] = _setting("otp_max_attempts")
    otp_max_per_hour: Mapped[int] = _setting("otp_max_per_hour")

    failsafe_minutes: Mapped[int] = _setting("failsafe_minutes")

    face_sample_seconds: Mapped[int] = _setting("face_sample_seconds")
    face_presence_ratio: Mapped[float] = _setting("face_presence_ratio")
    face_grace_seconds: Mapped[int] = _setting("face_grace_seconds")

    repeat_call_window_seconds: Mapped[int] = _setting("repeat_call_window_seconds")
    repeat_call_threshold: Mapped[int] = _setting("repeat_call_threshold")

    payment_app_package: Mapped[str | None] = _setting("payment_app_package", type_=String(255))

    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PendingSetting(Base):
    """A lock-weakening change waiting for its effective study day (anti-cheat)."""

    __tablename__ = "pending_settings"
    __table_args__ = (UniqueConstraint("user_id", "field"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    field: Mapped[str] = mapped_column(String(64))
    value: Mapped[Any] = mapped_column(JSONB)
    effective_date: Mapped[date]
    created_at: Mapped[datetime]


class ActivityRule(Base):
    """App / domain allow- and blocklist entries.

    A rule applies on study dates where active_from <= date < active_until.
    Adding an ALLOW (weakening) starts tomorrow; removing a BLOCK (weakening) ends tonight.
    """

    __tablename__ = "activity_rules"
    __table_args__ = (UniqueConstraint("user_id", "kind", "action", "pattern"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[RuleKind] = mapped_column(pg_enum(RuleKind, "rule_kind"))
    action: Mapped[RuleAction] = mapped_column(pg_enum(RuleAction, "rule_action"))
    pattern: Mapped[str] = mapped_column(String(255))
    active_from: Mapped[date]
    active_until: Mapped[date | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
