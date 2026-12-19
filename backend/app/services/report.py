"""The monthly report (spec 4.8). Read-only: everything is derived from what is already stored.

A month is the study days whose study_date falls in it (so 02:00 on 1 March still belongs to
February, like everything else that uses the 05:00 reset). Events without a study day (calls,
unlocks) are placed by the same rule: [reset on the 1st, reset on the 1st of the next month).

Definitions (Jay's Phase 7 choices):
- Daily average, best and worst day use *finished* days only: every day of the month that has
  closed, including missed ones. Today is left out until it ends.
- Debt counts *new* debt once: each finished day's shortfall on its own target. Old debt that
  wasn't paid and carries again is not counted again. Paid back and over-the-cap (written off)
  are shown separately, and the debt still owed: now for this month, at the end for past ones.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    CallDirection,
    CallEvent,
    CallOutcome,
    DayStatus,
    StudyDay,
    StudyMinute,
    UnlockEvent,
    UnlockType,
)
from app.services.daytime import boundary, split_progress, study_date_for
from app.services.errors import DomainError
from app.services.study_day import current_study_date, ensure_current_day, load_settings

TOP_ACTIVITIES = 10


@dataclass(frozen=True)
class Month:
    year: int
    month: int

    @classmethod
    def parse(cls, value: str) -> "Month":
        year, month = value.split("-")
        return cls(int(year), int(month))

    @classmethod
    def of(cls, day: date) -> "Month":
        return cls(day.year, day.month)

    @property
    def first(self) -> date:
        return date(self.year, self.month, 1)

    @property
    def next(self) -> "Month":
        return Month(self.year + self.month // 12, self.month % 12 + 1)

    def __str__(self) -> str:
        return f"{self.year:04d}-{self.month:02d}"


@dataclass(frozen=True)
class DayLine:
    day: StudyDay
    finished: bool
    emergency_unlocks: int
    failsafe_unlocks: int


@dataclass(frozen=True)
class Activity:
    label: str
    is_domain: bool
    minutes: int


@dataclass
class Report:
    month: Month
    current_month: Month
    first_month: Month
    timezone: str
    days: list[DayLine]
    # study time
    total_verified: int = 0
    finished_days: int = 0
    average: int | None = None
    best: StudyDay | None = None
    worst: StudyDay | None = None
    # target
    met_days: int = 0
    missed_days: int = 0
    # debt
    times_carried: int = 0
    new_debt: int = 0
    paid_back: int = 0
    written_off: int = 0
    debt_owed: int = 0
    debt_is_current: bool = False
    # events
    emergencies: list[UnlockEvent] = field(default_factory=list)
    failsafes: list[UnlockEvent] = field(default_factory=list)
    calls: Counter[tuple[CallDirection, CallOutcome]] = field(default_factory=Counter)
    activities: list[Activity] = field(default_factory=list)


def build_report(db: Session, user_id: int, now: datetime, month: Month | None) -> Report:
    latest = ensure_current_day(db, user_id, now)  # rollover first, so closed days are closed
    settings = load_settings(db, user_id)
    tz = ZoneInfo(settings.timezone)
    current = Month.of(current_study_date(settings, now))
    month = month or current
    if (month.year, month.month) > (current.year, current.month):
        raise DomainError("future_month", "That month hasn't started yet.", 400)
    first_day = db.scalar(select(func.min(StudyDay.study_date)).where(StudyDay.user_id == user_id))
    first_month = Month.of(first_day) if first_day else current

    window = (boundary(month.first, settings.day_reset_time, tz),
              boundary(month.next.first, settings.day_reset_time, tz))
    days = list(db.scalars(
        select(StudyDay).where(
            StudyDay.user_id == user_id,
            StudyDay.study_date >= month.first,
            StudyDay.study_date < month.next.first,
        ).order_by(StudyDay.study_date)
    ))
    unlocks = list(db.scalars(
        select(UnlockEvent).where(
            UnlockEvent.user_id == user_id,
            UnlockEvent.type.in_([UnlockType.EMERGENCY, UnlockType.FAILSAFE]),
            UnlockEvent.started_at >= window[0],
            UnlockEvent.started_at < window[1],
        ).order_by(UnlockEvent.started_at)
    ))
    report = Report(
        month=month, current_month=current, first_month=first_month,
        timezone=settings.timezone, days=[],
        emergencies=[u for u in unlocks if u.type == UnlockType.EMERGENCY],
        failsafes=[u for u in unlocks if u.type == UnlockType.FAILSAFE],
    )

    by_day: dict[date, Counter[UnlockType]] = {}
    for u in unlocks:
        by_day.setdefault(_study_date(u.started_at, days, settings, tz), Counter())[u.type] += 1

    finished: list[StudyDay] = []
    for d in days:
        done = d.closed_at is not None
        counts = by_day.get(d.study_date, Counter())
        report.days.append(DayLine(d, done, counts[UnlockType.EMERGENCY],
                                   counts[UnlockType.FAILSAFE]))
        report.total_verified += d.verified_minutes
        report.written_off += d.written_off_minutes
        debt_done, target_done = split_progress(
            d.verified_minutes, d.debt_required_minutes, d.target_minutes
        )
        report.paid_back += debt_done
        report.met_days += d.status == DayStatus.MET  # today counts once it's met
        if not done:
            continue
        finished.append(d)
        report.missed_days += d.status == DayStatus.MISSED
        debt_out = d.debt_out_minutes or 0
        if debt_out > 0:
            report.times_carried += 1
            # What's left of the old debt carries again; only the rest is new.
            report.new_debt += max(0, debt_out - (d.debt_required_minutes - debt_done))

    report.finished_days = len(finished)
    if finished:
        report.average = round(sum(d.verified_minutes for d in finished) / len(finished))
        # Ties go to the earlier day.
        report.best = max(finished, key=lambda d: (d.verified_minutes, -d.study_date.toordinal()))
        report.worst = min(finished, key=lambda d: (d.verified_minutes, d.study_date.toordinal()))

    report.debt_is_current = month == current
    if report.debt_is_current:
        # Owed right now: old debt today hasn't paid off yet (a finalizing day's debt_out).
        if latest.closed_at is not None:
            report.debt_owed = latest.debt_out_minutes or 0
        else:
            debt_done, _ = split_progress(
                latest.verified_minutes, latest.debt_required_minutes, latest.target_minutes
            )
            report.debt_owed = latest.debt_required_minutes - debt_done
    elif finished:
        report.debt_owed = finished[-1].debt_out_minutes or 0

    report.calls = Counter({
        (direction, outcome): count
        for direction, outcome, count in db.execute(
            select(CallEvent.direction, CallEvent.outcome, func.count())
            .where(
                CallEvent.user_id == user_id,
                CallEvent.occurred_at >= window[0],
                CallEvent.occurred_at < window[1],
            )
            .group_by(CallEvent.direction, CallEvent.outcome)
        ).all()
    })

    if days:
        label = func.coalesce(StudyMinute.domain, StudyMinute.app_name, StudyMinute.app_bundle_id)
        rows = db.execute(
            select(label, StudyMinute.domain.is_not(None), func.count())
            .where(StudyMinute.study_day_id.in_([d.id for d in days]))
            .group_by(label, StudyMinute.domain.is_not(None))
            .order_by(func.count().desc(), label)
            .limit(TOP_ACTIVITIES)
        ).all()
        report.activities = [
            Activity(name or "Unknown app", bool(is_domain), minutes)
            for name, is_domain, minutes in rows
        ]
    return report


def _study_date(instant: datetime, days: list[StudyDay], settings, tz: ZoneInfo) -> date:
    for d in days:
        if d.starts_at <= instant < d.ends_at:
            return d.study_date
    return study_date_for(instant, settings.day_reset_time, tz)
