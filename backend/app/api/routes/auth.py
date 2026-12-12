from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import ClockDep, DbDep, UserPrincipal
from app.models import Device
from app.models import User as UserModel
from app.schemas.auth import (
    DeviceOut,
    LoginIn,
    MeOut,
    PairingClaimIn,
    PairingClaimOut,
    PairingCodeIn,
    PairingCodeOut,
    TokenOut,
)
from app.security import create_user_token, verify_password
from app.services.errors import DomainError
from app.services.pairing import claim_pairing_code, create_pairing_code

router = APIRouter(tags=["auth & devices"])


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: DbDep, clock: ClockDep) -> TokenOut:
    user = db.scalar(select(UserModel).where(UserModel.username == body.username))
    if not verify_password(user.password_hash if user else None, body.password) or user is None:
        raise DomainError("invalid_credentials", "Wrong username or password", 401)
    token, expires_at = create_user_token(user.id, clock.now())
    return TokenOut(access_token=token, expires_at=expires_at)


@router.get("/auth/me", response_model=MeOut)
def me(principal: UserPrincipal, db: DbDep) -> UserModel:
    return db.get(UserModel, principal.user_id)


@router.post("/pairing/codes", response_model=PairingCodeOut, status_code=201)
def new_pairing_code(
    body: PairingCodeIn, principal: UserPrincipal, db: DbDep, clock: ClockDep
) -> PairingCodeOut:
    issued = create_pairing_code(db, principal.user_id, body.device_kind, clock.now())
    db.commit()
    return PairingCodeOut(code=issued.code, expires_at=issued.expires_at,
                          device_kind=issued.device_kind)


@router.post("/pairing/claim", response_model=PairingClaimOut, status_code=201)
def claim_code(body: PairingClaimIn, db: DbDep, clock: ClockDep) -> PairingClaimOut:
    paired = claim_pairing_code(db, body.code, body.device_name, clock.now())
    db.commit()
    return PairingClaimOut(device=DeviceOut.model_validate(paired.device), token=paired.token)


@router.get("/devices", response_model=list[DeviceOut])
def list_devices(principal: UserPrincipal, db: DbDep) -> list[Device]:
    return list(db.scalars(
        select(Device).where(Device.user_id == principal.user_id).order_by(Device.id)
    ))


@router.delete("/devices/{device_id}", response_model=DeviceOut)
def revoke_device(device_id: int, principal: UserPrincipal, db: DbDep, clock: ClockDep) -> Device:
    device = db.get(Device, device_id)
    if device is None or device.user_id != principal.user_id:
        raise DomainError("not_found", "Device not found", 404)
    if device.revoked_at is None:
        device.revoked_at = clock.now()
        db.commit()
    return device
