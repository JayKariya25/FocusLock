"""Emergency unlock: reason (dashboard) → one-time code → typed on the locked phone."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import Device, Otp, UnlockEvent, UnlockType
from app.security import constant_time_equals, generate_otp, keyed_hash
from app.services.errors import DomainError
from app.services.lock_state import compute_status
from app.services.study_day import ensure_current_day, load_settings

MIN_REASON_LENGTH = 20
RATE_WINDOW = timedelta(hours=1)


@dataclass(frozen=True)
class IssuedOtp:
    otp: Otp
    code: str  # shown to the user exactly once, never stored


@dataclass(frozen=True)
class RedeemResult:
    event: UnlockEvent | None = None
    error: str | None = None
    attempts_left: int | None = None


def issue_otp(db: Session, user_id: int, reason: str, now: datetime) -> IssuedOtp:
    reason = reason.strip()
    if len(reason) < MIN_REASON_LENGTH:
        raise DomainError(
            "reason_too_short", f"Reason must be at least {MIN_REASON_LENGTH} characters.", 422
        )
    status = compute_status(db, user_id, now)
    if not status.locked:
        raise DomainError("not_locked", "The phone isn't locked right now.", 409,
                          extra={"lock_reason": status.reason})
    settings = status.settings

    window_start = now - RATE_WINDOW
    issued_recently, oldest = db.execute(
        select(func.count(Otp.id), func.min(Otp.created_at))
        .where(Otp.user_id == user_id, Otp.created_at > window_start)
    ).one()
    if issued_recently >= settings.otp_max_per_hour:
        retry_after = int((oldest + RATE_WINDOW - now).total_seconds()) + 1
        raise DomainError(
            "rate_limited",
            f"At most {settings.otp_max_per_hour} emergency codes per hour.",
            429,
            extra={"retry_after_seconds": retry_after},
            headers={"Retry-After": str(retry_after)},
        )

    # Only one live code at a time.
    db.execute(
        update(Otp)
        .where(Otp.user_id == user_id, Otp.used_at.is_(None), Otp.invalidated_at.is_(None))
        .values(invalidated_at=now)
    )
    code = generate_otp()
    otp = Otp(
        user_id=user_id, code_hmac=keyed_hash("otp", code), reason=reason, created_at=now,
        expires_at=now + timedelta(seconds=settings.otp_ttl_seconds), attempts=0,
    )
    db.add(otp)
    db.flush()
    return IssuedOtp(otp=otp, code=code)


def redeem_otp(db: Session, device: Device, code: str, now: datetime) -> RedeemResult:
    """Never raises for a wrong code: the attempt must be committed before reporting failure."""
    day = ensure_current_day(db, device.user_id, now)  # row-locks this user's state
    settings = load_settings(db, device.user_id)
    otp = db.scalar(
        select(Otp)
        .where(
            Otp.user_id == device.user_id,
            Otp.used_at.is_(None),
            Otp.invalidated_at.is_(None),
            Otp.expires_at > now,
        )
        .order_by(Otp.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    if otp is None:
        return RedeemResult(error="no_active_otp")

    if otp.attempts >= settings.otp_max_attempts:
        otp.invalidated_at = now
        return RedeemResult(error="too_many_attempts", attempts_left=0)

    otp.attempts += 1
    if not constant_time_equals(otp.code_hmac, keyed_hash("otp", code)):
        attempts_left = max(0, settings.otp_max_attempts - otp.attempts)
        if attempts_left == 0:
            otp.invalidated_at = now
        return RedeemResult(error="invalid_code", attempts_left=attempts_left)

    otp.used_at = now
    event = UnlockEvent(
        user_id=device.user_id,
        study_day_id=day.id,
        device_id=device.id,
        type=UnlockType.EMERGENCY,
        reason=otp.reason,
        started_at=now,
        ends_at=now + timedelta(minutes=settings.emergency_unlock_minutes),
        otp_id=otp.id,
    )
    db.add(event)
    db.flush()
    return RedeemResult(event=event)
