"""Answers the phone's only question: should I be locked right now?"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DayStatus, StudyDay, UnlockEvent, UnlockType, UserSettings
from app.services.daytime import split_progress
from app.services.study_day import ensure_current_day, load_settings, next_planned_start


class LockReason(StrEnum):
    # locked
    STUDY_REQUIRED = "STUDY_REQUIRED"      # day running, requirement not met
    CARRIED_DEBT = "CARRIED_DEBT"          # day not started yet but yesterday left debt
    # unlocked
    NOT_STARTED = "NOT_STARTED"            # day not started and no debt
    TARGET_MET = "TARGET_MET"
    EMERGENCY_UNLOCK = "EMERGENCY_UNLOCK"  # temporary OTP window; time is still owed


@dataclass(frozen=True)
class Status:
    now: datetime
    day: StudyDay
    settings: UserSettings
    locked: bool
    reason: LockReason
    unlocked_until: datetime | None
    debt_done: int
    target_done: int
    tomorrow_start_at: datetime | None = None  # a start time already set for tomorrow

    @property
    def finalizing(self) -> bool:
        return self.now >= self.day.ends_at

    @property
    def remaining_minutes(self) -> int:
        return max(0, self.day.required_minutes - self.day.verified_minutes)


def active_emergency(db: Session, user_id: int, now: datetime) -> UnlockEvent | None:
    return db.scalar(
        select(UnlockEvent)
        .where(
            UnlockEvent.user_id == user_id,
            UnlockEvent.type == UnlockType.EMERGENCY,
            UnlockEvent.started_at <= now,
            UnlockEvent.ends_at > now,
        )
        .order_by(UnlockEvent.ends_at.desc())
        .limit(1)
    )


def compute_status(db: Session, user_id: int, now: datetime) -> Status:
    day = ensure_current_day(db, user_id, now)
    settings = load_settings(db, user_id)

    if day.status == DayStatus.ACTIVE:
        locked, reason = True, LockReason.STUDY_REQUIRED
    elif day.status == DayStatus.PENDING and day.debt_required_minutes > 0:
        locked, reason = True, LockReason.CARRIED_DEBT
    elif day.status == DayStatus.PENDING:
        locked, reason = False, LockReason.NOT_STARTED
    else:
        locked, reason = False, LockReason.TARGET_MET

    unlocked_until = None
    if locked and (emergency := active_emergency(db, user_id, now)) is not None:
        locked, reason, unlocked_until = False, LockReason.EMERGENCY_UNLOCK, emergency.ends_at

    debt_done, target_done = split_progress(
        day.verified_minutes, day.debt_required_minutes, day.target_minutes
    )
    return Status(
        now=now, day=day, settings=settings, locked=locked, reason=reason,
        unlocked_until=unlocked_until, debt_done=debt_done, target_done=target_done,
        tomorrow_start_at=planned.start_at
        if (planned := next_planned_start(db, user_id, day.study_date)) else None,
    )
