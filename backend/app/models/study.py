from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, pg_enum
from app.models.enums import DayStatus, StartSource


class StudyDay(Base):
    """One study day, [starts_at, ends_at) — by default 05:00 to 05:00 local time.

    Requirement fields are snapshotted when the day opens:
        required = target_minutes + debt_required_minutes  (<= the cap)
    Verified minutes count toward debt_required first, then toward the target.
    """

    __tablename__ = "study_days"
    __table_args__ = (
        UniqueConstraint("user_id", "study_date"),
        CheckConstraint("required_minutes = target_minutes + debt_required_minutes",
                        name="required_is_sum"),
        CheckConstraint("ends_at > starts_at", name="positive_length"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    study_date: Mapped[date]
    status: Mapped[DayStatus] = mapped_column(pg_enum(DayStatus, "day_status"))

    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    # Set from the dashboard for this one day ("start at 10:00"); null = only Start Day starts it.
    scheduled_start_at: Mapped[datetime | None]

    target_minutes: Mapped[int]          # today's target (enforced part)
    carried_debt_minutes: Mapped[int]    # debt received from the previous day (raw)
    debt_required_minutes: Mapped[int]   # part of that debt enforced today
    written_off_minutes: Mapped[int]     # debt beyond the cap: recorded, never enforced
    required_minutes: Mapped[int]        # target + enforced debt

    verified_minutes: Mapped[int] = mapped_column(default=0, server_default="0")
    debt_out_minutes: Mapped[int | None]  # set when the day closes

    started_at: Mapped[datetime | None]
    start_source: Mapped[StartSource | None] = mapped_column(pg_enum(StartSource, "start_source"))
    met_at: Mapped[datetime | None]
    closed_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PlannedStart(Base):
    """A start time set for tomorrow, before tomorrow's study_days row exists.

    Moved onto the day (scheduled_start_at) when that day opens, then deleted.
    """

    __tablename__ = "planned_starts"
    __table_args__ = (UniqueConstraint("user_id", "study_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    study_date: Mapped[date]
    start_at: Mapped[datetime]
    created_at: Mapped[datetime]


class StudyMinute(Base):
    """One verified study minute. Unique per (user, minute) so nothing counts twice —
    not on retries and not if two Macs report the same minute."""

    __tablename__ = "study_minutes"
    __table_args__ = (
        UniqueConstraint("user_id", "minute_ts"),
        CheckConstraint("face_ratio BETWEEN 0 AND 100", name="face_ratio_percent"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"))
    study_day_id: Mapped[int] = mapped_column(
        ForeignKey("study_days.id", ondelete="CASCADE"), index=True
    )
    minute_ts: Mapped[datetime]
    app_bundle_id: Mapped[str | None] = mapped_column(String(255))
    app_name: Mapped[str | None] = mapped_column(String(255))
    domain: Mapped[str | None] = mapped_column(String(255))
    # Share of webcam samples with a face, 0–100. Only this number ever leaves the Mac.
    face_ratio: Mapped[int] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Task(Base):
    """Optional, informational checklist item for a study day."""

    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    study_day_id: Mapped[int] = mapped_column(
        ForeignKey("study_days.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    done: Mapped[bool] = mapped_column(default=False, server_default="false")
    position: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
