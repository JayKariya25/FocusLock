"""Ingest of verified study minutes from the Mac agent.

The agent sends batches (normally the last minute; after an outage, everything it buffered).
Each minute is classified:
  accepted    – stored and counted toward the open day
  duplicate   – that minute was already stored (retry, or a second Mac)
  not_counted – before Start Day / auto-start, or belongs to a day that hasn't opened yet
  rejected    – in the future, or belongs to a day that is already closed
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models import DayStatus, Device, StudyDay, StudyMinute
from app.services.daytime import floor_minute
from app.services.study_day import ensure_current_day, mark_met_if_done

CLOCK_SKEW = timedelta(seconds=60)


@dataclass(frozen=True)
class MinuteReport:
    minute_ts: datetime
    face_ratio: int
    app_bundle_id: str | None = None
    app_name: str | None = None
    domain: str | None = None


@dataclass
class IngestResult:
    day: StudyDay
    accepted: int = 0
    duplicates: int = 0
    not_counted: int = 0
    rejected: int = 0


def ingest_minutes(
    db: Session, device: Device, minutes: list[MinuteReport], now: datetime
) -> IngestResult:
    day = ensure_current_day(db, device.user_id, now)
    result = IngestResult(day=day)
    counting = day.status in (DayStatus.ACTIVE, DayStatus.MET) and day.started_at is not None
    counting_from = floor_minute(day.started_at) if day.started_at else None

    rows: dict[datetime, dict] = {}
    for m in minutes:
        ts = floor_minute(m.minute_ts.astimezone(UTC))
        if ts > now + CLOCK_SKEW or ts < day.starts_at:
            result.rejected += 1
        elif ts >= day.ends_at or not counting or ts < counting_from:
            result.not_counted += 1
        elif ts in rows:
            result.duplicates += 1
        else:
            rows[ts] = {
                "user_id": device.user_id, "device_id": device.id, "study_day_id": day.id,
                "minute_ts": ts, "face_ratio": m.face_ratio, "app_bundle_id": m.app_bundle_id,
                "app_name": m.app_name, "domain": m.domain,
            }

    if rows:
        stmt = (
            pg_insert(StudyMinute)
            .values(list(rows.values()))
            .on_conflict_do_nothing(index_elements=["user_id", "minute_ts"])
            .returning(StudyMinute.id)
        )
        inserted = len(db.execute(stmt).all())
        result.accepted = inserted
        result.duplicates += len(rows) - inserted
        if inserted:
            day.verified_minutes = db.scalar(
                select(func.count()).select_from(StudyMinute)
                .where(StudyMinute.study_day_id == day.id)
            ) or 0
            mark_met_if_done(db, day, now)

    device.last_seen_at = now
    db.flush()
    return result
