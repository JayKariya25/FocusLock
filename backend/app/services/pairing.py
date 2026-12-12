"""Device pairing: the dashboard creates a short-lived code, the device trades it for a JWT."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_config
from app.models import Device, DeviceKind, PairingCode
from app.security import (
    create_device_token,
    generate_pairing_code,
    keyed_hash,
    normalize_pairing_code,
)
from app.services.errors import DomainError


@dataclass(frozen=True)
class IssuedPairingCode:
    code: str
    expires_at: datetime
    device_kind: DeviceKind


@dataclass(frozen=True)
class PairedDevice:
    device: Device
    token: str


def create_pairing_code(
    db: Session, user_id: int, kind: DeviceKind, now: datetime
) -> IssuedPairingCode:
    code = generate_pairing_code()
    expires_at = now + timedelta(minutes=get_config().pairing_code_ttl_minutes)
    db.add(PairingCode(
        user_id=user_id, code_hmac=keyed_hash("pair", normalize_pairing_code(code)),
        device_kind=kind, created_at=now, expires_at=expires_at,
    ))
    db.flush()
    return IssuedPairingCode(code=code, expires_at=expires_at, device_kind=kind)


def claim_pairing_code(db: Session, code: str, device_name: str, now: datetime) -> PairedDevice:
    pairing = db.scalar(
        select(PairingCode)
        .where(PairingCode.code_hmac == keyed_hash("pair", normalize_pairing_code(code)))
        .with_for_update()
    )
    if pairing is None or pairing.used_at is not None or pairing.expires_at <= now:
        raise DomainError("invalid_pairing_code", "Pairing code is invalid or expired.", 400)

    device = Device(
        user_id=pairing.user_id, kind=pairing.device_kind, name=device_name.strip(),
        created_at=now, last_seen_at=now,
    )
    db.add(device)
    db.flush()
    pairing.used_at = now
    pairing.used_by_device_id = device.id
    token = create_device_token(device.id, device.user_id, device.kind.value, now)
    return PairedDevice(device=device, token=token)
