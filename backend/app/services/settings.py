from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DayStatus, PendingSetting, UserSettings
from app.services import settings_policy
from app.services.errors import DomainError
from app.services.study_day import (
    ensure_current_day,
    load_settings,
    next_effective_date,
    recompute_requirement,
    refresh_auto_start,
)


@dataclass
class SettingsUpdate:
    applied_now: list[str] = field(default_factory=list)
    deferred: dict[str, date] = field(default_factory=dict)


def effective_values(settings: UserSettings) -> dict[str, Any]:
    return {name: getattr(settings, name) for name in settings_policy.EDITABLE_FIELDS}


def pending_changes(db: Session, user_id: int) -> list[PendingSetting]:
    return list(db.scalars(
        select(PendingSetting)
        .where(PendingSetting.user_id == user_id)
        .order_by(PendingSetting.field)
    ))


def update_settings(
    db: Session, user_id: int, changes: dict[str, Any], now: datetime
) -> SettingsUpdate:
    day = ensure_current_day(db, user_id, now)  # also row-locks the settings
    settings = load_settings(db, user_id)
    effective_date = next_effective_date(settings, now)
    pending = {row.field: row for row in pending_changes(db, user_id)}

    immediate: dict[str, Any] = {}
    deferred: dict[str, Any] = {}
    for name, new_value in changes.items():
        current = getattr(settings, name)
        if settings_policy.is_stricter_or_equal(
            name, current, new_value, day_reset=settings.day_reset_time
        ):
            immediate[name] = new_value
        else:
            deferred[name] = new_value

    # Validate both "today" (effective + immediate) and "from the next day" (+ pending).
    today_values = effective_values(settings) | immediate
    future_values = (
        effective_values(settings)
        | {n: settings_policy.decode(n, row.value) for n, row in pending.items()}
        | immediate
        | deferred
    )
    errors = settings_policy.validate(today_values) or settings_policy.validate(future_values)
    if errors:
        raise DomainError("invalid_settings", "; ".join(errors), 422)

    changed = False
    for name, value in immediate.items():
        if name in pending:  # a stricter (or equal) value cancels any pending weakening
            db.delete(pending.pop(name))
        if getattr(settings, name) != value:
            setattr(settings, name, value)
            changed = True

    for name, value in deferred.items():
        row = pending.get(name)
        if row is None:
            db.add(PendingSetting(
                user_id=user_id, field=name, value=settings_policy.encode(name, value),
                effective_date=effective_date, created_at=now,
            ))
        else:
            row.value = settings_policy.encode(name, value)
            row.effective_date = effective_date
            row.created_at = now

    if changed:
        settings.config_version += 1
        settings.updated_at = now
        _apply_to_open_day(day, settings, set(immediate), now)

    db.flush()
    return SettingsUpdate(
        applied_now=sorted(immediate),
        deferred={name: effective_date for name in sorted(deferred)},
    )


def _apply_to_open_day(day, settings: UserSettings, fields: set[str], now: datetime) -> None:
    """Stricter changes take effect on today's open day too (never on a finalizing one)."""
    if day.closed_at is not None or now >= day.ends_at:
        return
    if fields & {"daily_target_minutes", "max_required_minutes"} and day.status in (
        DayStatus.PENDING, DayStatus.ACTIVE
    ):
        recompute_requirement(day, settings)
    if "auto_start_time" in fields:
        refresh_auto_start(day, settings, now)
