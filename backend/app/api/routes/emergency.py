from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import AndroidDevice, ClockDep, DbDep, UserPrincipal
from app.models import CallEvent, EmergencyContact, UnlockEvent
from app.schemas.activity import (
    CallEventOut,
    EventSyncIn,
    EventSyncOut,
    OtpOut,
    OtpRedeemIn,
    OtpRequestIn,
    UnlockEventOut,
)
from app.schemas.status import StatusOut
from app.services.errors import DomainError
from app.services.events import CallReport, FailsafeReport, sync_events
from app.services.lock_state import compute_status
from app.services.otp import issue_otp, redeem_otp
from app.services.study_day import load_settings

router = APIRouter(tags=["emergency & events"])


@router.post("/emergency/otp", response_model=OtpOut, status_code=201)
def request_otp(body: OtpRequestIn, principal: UserPrincipal, db: DbDep, clock: ClockDep) -> OtpOut:
    issued = issue_otp(db, principal.user_id, body.reason, clock.now())
    settings = load_settings(db, principal.user_id)
    db.commit()
    return OtpOut(code=issued.code, expires_at=issued.otp.expires_at,
                  max_attempts=settings.otp_max_attempts)


@router.post("/emergency/redeem", response_model=StatusOut)
def redeem(body: OtpRedeemIn, device: AndroidDevice, db: DbDep, clock: ClockDep) -> StatusOut:
    now = clock.now()
    result = redeem_otp(db, device, body.code, now)
    db.commit()  # persist the attempt counter even when the code is wrong
    if result.error is not None:
        messages = {
            "no_active_otp": "No active emergency code. Request one from the dashboard.",
            "invalid_code": "Wrong code.",
            "too_many_attempts": "Too many wrong attempts; request a new code.",
        }
        raise DomainError(result.error, messages[result.error], 400,
                          extra={"attempts_left": result.attempts_left})
    status = compute_status(db, device.user_id, now)
    db.commit()
    return StatusOut.build(status)


@router.get("/unlock-events", response_model=list[UnlockEventOut])
def list_unlock_events(
    principal: UserPrincipal, db: DbDep, limit: int = Query(default=50, ge=1, le=500)
) -> list[UnlockEvent]:
    return list(db.scalars(
        select(UnlockEvent).where(UnlockEvent.user_id == principal.user_id)
        .order_by(UnlockEvent.started_at.desc()).limit(limit)
    ))


@router.get("/call-events", response_model=list[CallEventOut])
def list_call_events(
    principal: UserPrincipal, db: DbDep, limit: int = Query(default=100, ge=1, le=1000)
) -> list[CallEventOut]:
    """Calls screened while the phone was locked, newest first."""
    rows = db.execute(
        select(CallEvent, EmergencyContact.name)
        .outerjoin(EmergencyContact, EmergencyContact.id == CallEvent.contact_id)
        .where(CallEvent.user_id == principal.user_id)
        .order_by(CallEvent.occurred_at.desc(), CallEvent.id.desc()).limit(limit)
    ).all()
    return [
        CallEventOut(
            id=e.id, occurred_at=e.occurred_at, direction=e.direction, outcome=e.outcome,
            contact_id=e.contact_id, contact_name=name, phone_number=e.phone_number,
            device_id=e.device_id,
        )
        for e, name in rows
    ]


@router.post("/events/sync", response_model=EventSyncOut)
def sync(body: EventSyncIn, device: AndroidDevice, db: DbDep, clock: ClockDep) -> EventSyncOut:
    result = sync_events(
        db, device,
        [FailsafeReport(**f.model_dump()) for f in body.failsafe_unlocks],
        [CallReport(**c.model_dump()) for c in body.calls],
        clock.now(),
    )
    db.commit()
    return EventSyncOut(**result.__dict__)
