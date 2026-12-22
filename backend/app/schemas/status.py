from datetime import date, datetime

from app.models import DayStatus, StartSource, StudyDay
from app.schemas.common import ApiModel
from app.services.lock_state import LockReason, Status


class DayOut(ApiModel):
    study_date: date
    status: DayStatus
    starts_at: datetime
    ends_at: datetime
    scheduled_start_at: datetime | None  # set on the dashboard; null = waits for Start Day
    started_at: datetime | None
    start_source: StartSource | None
    met_at: datetime | None
    closed_at: datetime | None


class ProgressBar(ApiModel):
    required_minutes: int
    done_minutes: int


class ProgressOut(ApiModel):
    verified_minutes: int
    required_minutes: int
    remaining_minutes: int
    carried_debt_minutes: int
    written_off_minutes: int
    # Two bars: yesterday's debt is paid first, then today's target.
    debt: ProgressBar
    target: ProgressBar


class LockOut(ApiModel):
    locked: bool
    reason: LockReason
    unlocked_until: datetime | None


class StatusOut(ApiModel):
    server_time: datetime
    config_version: int
    finalizing: bool  # previous day is in its late-heartbeat grace window
    day: DayOut
    progress: ProgressOut
    lock: LockOut
    tomorrow_start_at: datetime | None  # tomorrow's start time, if one is already set

    @classmethod
    def build(cls, status: Status) -> "StatusOut":
        day = status.day
        return cls(
            server_time=status.now,
            config_version=status.settings.config_version,
            finalizing=status.finalizing,
            day=DayOut.model_validate(day),
            progress=ProgressOut(
                verified_minutes=day.verified_minutes,
                required_minutes=day.required_minutes,
                remaining_minutes=status.remaining_minutes,
                carried_debt_minutes=day.carried_debt_minutes,
                written_off_minutes=day.written_off_minutes,
                debt=ProgressBar(required_minutes=day.debt_required_minutes,
                                 done_minutes=status.debt_done),
                target=ProgressBar(required_minutes=day.target_minutes,
                                   done_minutes=status.target_done),
            ),
            lock=LockOut(locked=status.locked, reason=status.reason,
                         unlocked_until=status.unlocked_until),
            tomorrow_start_at=status.tomorrow_start_at,
        )


class DaySummaryOut(DayOut):
    target_minutes: int
    carried_debt_minutes: int
    debt_required_minutes: int
    written_off_minutes: int
    required_minutes: int
    verified_minutes: int
    debt_out_minutes: int | None

    @classmethod
    def build(cls, day: StudyDay) -> "DaySummaryOut":
        return cls.model_validate(day)
