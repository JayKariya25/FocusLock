"""Sync of events the phone queued offline (Room): failsafe unlocks and call screening."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import (
    CallDirection,
    CallEvent,
    CallOutcome,
    Device,
    EmergencyContact,
    StudyDay,
    UnlockEvent,
    UnlockType,
)
from app.services.errors import DomainError
from app.services.study_day import ensure_current_day

CLOCK_SKEW = timedelta(minutes=5)


@dataclass(frozen=True)
class FailsafeReport:
    client_event_id: uuid.UUID
    started_at: datetime
    ended_at: datetime | None


@dataclass(frozen=True)
class CallReport:
    client_event_id: uuid.UUID
    occurred_at: datetime
    direction: CallDirection
    outcome: CallOutcome
    phone_number: str | None


@dataclass
class SyncResult:
    failsafe_upserted: int = 0
    calls_inserted: int = 0
    calls_duplicate: int = 0


def sync_events(
    db: Session, device: Device, failsafes: list[FailsafeReport], calls: list[CallReport],
    now: datetime,
) -> SyncResult:
    ensure_current_day(db, device.user_id, now)
    result = SyncResult()
    for item in [*(f.started_at for f in failsafes), *(c.occurred_at for c in calls)]:
        if item > now + CLOCK_SKEW:
            raise DomainError("future_event", "Event timestamp is in the future", 422)

    for f in failsafes:
        if f.ended_at is not None and f.ended_at < f.started_at:
            raise DomainError("invalid_event", "Failsafe ended before it started", 422)
        stmt = (
            pg_insert(UnlockEvent)
            .values(
                user_id=device.user_id, device_id=device.id, type=UnlockType.FAILSAFE,
                reason="No backend contact — failsafe unlock",
                started_at=f.started_at, ends_at=f.ended_at, client_event_id=f.client_event_id,
                study_day_id=_day_containing(db, device.user_id, f.started_at),
            )
            .on_conflict_do_update(
                index_elements=["user_id", "client_event_id"],
                # Phone may sync an ongoing failsafe first and its end later.
                set_={"ends_at": f.ended_at} if f.ended_at else {"device_id": device.id},
            )
        )
        db.execute(stmt)
        result.failsafe_upserted += 1

    contacts = {
        c.phone_e164: c.id
        for c in db.scalars(
            select(EmergencyContact).where(EmergencyContact.user_id == device.user_id)
        )
    }
    for c in calls:
        contact_id = contacts.get(c.phone_number or "")
        inserted = db.execute(
            pg_insert(CallEvent)
            .values(
                user_id=device.user_id, device_id=device.id, contact_id=contact_id,
                # Privacy: only emergency contacts' numbers are kept. A stranger's call is
                # counted, but their number is dropped even if an older app build sent it.
                phone_number=c.phone_number if contact_id is not None else None,
                direction=c.direction, outcome=c.outcome,
                occurred_at=c.occurred_at, client_event_id=c.client_event_id,
            )
            .on_conflict_do_nothing(index_elements=["user_id", "client_event_id"])
            .returning(CallEvent.id)
        ).first()
        if inserted:
            result.calls_inserted += 1
        else:
            result.calls_duplicate += 1

    device.last_seen_at = now
    db.flush()
    return result


def _day_containing(db: Session, user_id: int, instant: datetime) -> int | None:
    return db.scalar(
        select(StudyDay.id).where(
            StudyDay.user_id == user_id, StudyDay.starts_at <= instant, StudyDay.ends_at > instant
        )
    )
