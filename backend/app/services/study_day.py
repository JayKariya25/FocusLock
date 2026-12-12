"""The study-day state machine.

    PENDING ──Start Day / auto-start──▶ ACTIVE ──verified >= required──▶ MET
                                          │
                       day ends (+ late grace) without meeting it
                                          ▼
                                       MISSED  → debt = required − verified carried forward

Rollover is lazy and idempotent: every request calls ensure_current_day(), which closes
finished days (only after the late-heartbeat grace window) and opens the next ones. No cron
job is needed, so a sleeping free-tier host catches up correctly on the next request.
"""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    ActivityRule,
    DayStatus,
    PendingSetting,
    StartSource,
    StudyDay,
    UnlockEvent,
    UnlockType,
    UserSettings,
)
from app.services import settings_policy
from app.services.daytime import (
    auto_start_instant,
    boundary,
    compute_requirement,
    study_date_for,
)
from app.services.errors import DomainError

# Upper bound on how many missed days one request may catch up on (backend asleep for a year).
MAX_CATCHUP_DAYS = 400


def load_settings(db: Session, user_id: int, *, lock: bool = False) -> UserSettings:
    stmt = select(UserSettings).where(UserSettings.user_id == user_id)
    if lock:
        # Serialises all state-changing work per user (rollover, ingest, OTP attempts).
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    settings = db.scalar(stmt)
    if settings is None:
        raise DomainError("settings_missing", "User has no settings row", 500)
    return settings


def current_study_date(settings: UserSettings, now: datetime) -> date:
    return study_date_for(now, settings.day_reset_time, ZoneInfo(settings.timezone))


def next_effective_date(settings: UserSettings, now: datetime) -> date:
    """The first study day a lock-weakening change may affect."""
    return current_study_date(settings, now) + timedelta(days=1)


def close_deadline(day: StudyDay, settings: UserSettings) -> datetime:
    return day.ends_at + timedelta(minutes=settings.late_heartbeat_grace_minutes)


def ensure_current_day(db: Session, user_id: int, now: datetime) -> StudyDay:
    """Return the open study day, closing/opening days as time has passed.

    Between ends_at and ends_at + grace the *previous* day is still returned (it is
    "finalizing") so late heartbeats can land in it; the next day opens after that.
    """
    settings = load_settings(db, user_id, lock=True)
    day = db.scalar(
        select(StudyDay)
        .where(StudyDay.user_id == user_id)
        .order_by(StudyDay.study_date.desc())
        .limit(1)
    )

    if day is None:
        first_date = current_study_date(settings, now)
        _apply_due_changes(db, settings, first_date)
        tz = ZoneInfo(settings.timezone)
        day = _open_day(
            db, settings, first_date,
            starts_at=boundary(first_date, settings.day_reset_time, tz),
            carried_debt=0,
        )

    for _ in range(MAX_CATCHUP_DAYS):
        if day.closed_at is None:
            deadline = close_deadline(day, settings)
            if now < deadline:
                break
            _maybe_auto_start(day, now)  # a day nobody started was auto-started at auto_start_at
            _close_day(day, deadline)
        next_date = day.study_date + timedelta(days=1)
        _apply_due_changes(db, settings, next_date)
        day = _open_day(
            db, settings, next_date,
            starts_at=day.ends_at,
            carried_debt=day.debt_out_minutes or 0,
        )
    else:
        raise DomainError("catchup_limit", "Too many days to catch up on", 500)

    _maybe_auto_start(day, now)
    db.flush()
    return day


def start_day(db: Session, user_id: int, now: datetime) -> StudyDay:
    day = ensure_current_day(db, user_id, now)
    if now >= day.ends_at:
        settings = load_settings(db, user_id)
        raise DomainError(
            "day_finalizing",
            "Yesterday is still accepting late study minutes. Try again in a few minutes.",
            409,
            extra={"retry_at": close_deadline(day, settings).isoformat()},
        )
    if day.status != DayStatus.PENDING:
        raise DomainError("day_already_started", "Today's study day has already started.", 409)
    day.status = DayStatus.ACTIVE
    day.started_at = now
    day.start_source = StartSource.MANUAL
    db.flush()
    return day


def mark_met_if_done(db: Session, day: StudyDay, now: datetime) -> None:
    if day.status == DayStatus.ACTIVE and day.verified_minutes >= day.required_minutes:
        day.status = DayStatus.MET
        day.met_at = now
        db.add(UnlockEvent(
            user_id=day.user_id, study_day_id=day.id, type=UnlockType.TARGET_MET, started_at=now,
        ))


def recompute_requirement(day: StudyDay, settings: UserSettings) -> None:
    """Re-derive today's requirement after a *stricter* target/cap change."""
    req = compute_requirement(
        settings.daily_target_minutes, day.carried_debt_minutes, settings.max_required_minutes
    )
    if req.required < day.required_minutes:
        return  # never loosen an open day
    day.target_minutes = req.target
    day.debt_required_minutes = req.debt
    day.written_off_minutes = req.written_off
    day.required_minutes = req.required


def refresh_auto_start(day: StudyDay, settings: UserSettings, now: datetime) -> None:
    """Apply an earlier auto-start time to today's still-pending day."""
    if day.status != DayStatus.PENDING:
        return
    candidate = auto_start_instant(
        day.study_date, settings.day_reset_time, settings.auto_start_time,
        ZoneInfo(settings.timezone),
    )
    if candidate < day.auto_start_at:
        day.auto_start_at = max(candidate, day.starts_at)
        _maybe_auto_start(day, now)


# --- internals ---------------------------------------------------------------

def _maybe_auto_start(day: StudyDay, now: datetime) -> None:
    if day.status == DayStatus.PENDING and now >= day.auto_start_at:
        day.status = DayStatus.ACTIVE
        day.started_at = day.auto_start_at
        day.start_source = StartSource.AUTO


def _close_day(day: StudyDay, closed_at: datetime) -> None:
    if day.verified_minutes >= day.required_minutes and day.status != DayStatus.PENDING:
        day.status = DayStatus.MET
        day.debt_out_minutes = 0
    else:
        day.status = DayStatus.MISSED
        # No credit for overflow: extra minutes are kept in stats only.
        day.debt_out_minutes = max(0, day.required_minutes - day.verified_minutes)
    day.closed_at = closed_at


def _open_day(
    db: Session, settings: UserSettings, study_date: date, *, starts_at: datetime,
    carried_debt: int,
) -> StudyDay:
    tz = ZoneInfo(settings.timezone)
    ends_at = boundary(study_date + timedelta(days=1), settings.day_reset_time, tz)
    while ends_at <= starts_at + timedelta(hours=1):  # guard against odd timezone jumps
        ends_at += timedelta(days=1)
    auto_start_at = auto_start_instant(
        study_date, settings.day_reset_time, settings.auto_start_time, tz
    )
    req = compute_requirement(
        settings.daily_target_minutes, carried_debt, settings.max_required_minutes
    )
    day = StudyDay(
        user_id=settings.user_id,
        study_date=study_date,
        status=DayStatus.PENDING,
        starts_at=starts_at,
        ends_at=ends_at,
        auto_start_at=min(max(auto_start_at, starts_at), ends_at - timedelta(minutes=1)),
        target_minutes=req.target,
        carried_debt_minutes=carried_debt,
        debt_required_minutes=req.debt,
        written_off_minutes=req.written_off,
        required_minutes=req.required,
        verified_minutes=0,
    )
    db.add(day)
    db.flush()
    return day


def _apply_due_changes(db: Session, settings: UserSettings, study_date: date) -> None:
    """At the start of a study day: activate pending weakening settings and expire rules."""
    pending = db.scalars(
        select(PendingSetting).where(
            PendingSetting.user_id == settings.user_id,
            PendingSetting.effective_date <= study_date,
        )
    ).all()
    for row in pending:
        setattr(settings, row.field, settings_policy.decode(row.field, row.value))
        db.delete(row)
    db.execute(
        delete(ActivityRule).where(
            ActivityRule.user_id == settings.user_id,
            ActivityRule.active_until.is_not(None),
            ActivityRule.active_until <= study_date,
        )
    )
    # A new day can activate pending rules/settings: tell devices to refetch config.
    settings.config_version += 1
    db.flush()
