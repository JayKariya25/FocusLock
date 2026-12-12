"""Pure functions for study-day boundaries and requirement math (no database)."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

MINUTES_PER_DAY = 24 * 60


def boundary(day: date, at: time, tz: ZoneInfo) -> datetime:
    """The UTC instant of local wall-clock time `at` on `day`."""
    return datetime.combine(day, at, tzinfo=tz).astimezone(UTC)


def study_date_for(instant: datetime, reset: time, tz: ZoneInfo) -> date:
    """Which study day an instant belongs to. 03:00 local belongs to the previous date."""
    local = instant.astimezone(tz)
    if local.time() < reset:
        return local.date() - timedelta(days=1)
    return local.date()


def offset_after_reset(at: time, reset: time) -> int:
    """Minutes from the day reset until wall-clock time `at` within the same study day."""
    return (at.hour * 60 + at.minute - reset.hour * 60 - reset.minute) % MINUTES_PER_DAY


def auto_start_instant(day: date, reset: time, auto_start: time, tz: ZoneInfo) -> datetime:
    local_date = day if auto_start >= reset else day + timedelta(days=1)
    return boundary(local_date, auto_start, tz)


def floor_minute(instant: datetime) -> datetime:
    return instant.astimezone(UTC).replace(second=0, microsecond=0)


@dataclass(frozen=True)
class Requirement:
    target: int        # target minutes enforced today
    debt: int          # carried debt enforced today
    written_off: int   # carried debt beyond the cap (recorded, not enforced)

    @property
    def required(self) -> int:
        return self.target + self.debt


def compute_requirement(target: int, carried_debt: int, cap: int) -> Requirement:
    """required = min(target + debt, cap).

    The cap trims debt, not the target: today's target is always owed in full (settings
    guarantee target <= cap) and only the excess *debt* is written off.
    """
    enforced_target = min(target, cap)
    enforced_debt = max(0, min(carried_debt, cap - enforced_target))
    written_off = (carried_debt - enforced_debt) + (target - enforced_target)
    return Requirement(target=enforced_target, debt=enforced_debt, written_off=written_off)


def split_progress(verified: int, debt_required: int, target_required: int) -> tuple[int, int]:
    """Verified minutes pay yesterday's debt first, then today's target."""
    debt_done = min(verified, debt_required)
    target_done = min(max(verified - debt_required, 0), target_required)
    return debt_done, target_done
