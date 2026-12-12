from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.clock import Clock, get_clock
from app.db import get_db
from app.models import Device, DeviceKind, User
from app.security import decode_token
from app.services.errors import DomainError

DbDep = Annotated[Session, Depends(get_db)]
ClockDep = Annotated[Clock, Depends(get_clock)]

_bearer = HTTPBearer(auto_error=False)
_LAST_SEEN_RESOLUTION = timedelta(seconds=60)


@dataclass(frozen=True)
class Principal:
    user_id: int
    device: Device | None = None

    @property
    def is_user(self) -> bool:
        return self.device is None


def _unauthorized(code: str = "unauthorized", message: str = "Not authenticated") -> DomainError:
    return DomainError(code, message, 401, headers={"WWW-Authenticate": "Bearer"})


def get_principal(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: DbDep,
    clock: ClockDep,
) -> Principal:
    if creds is None:
        raise _unauthorized()
    try:
        claims = decode_token(creds.credentials)
        subject = int(claims["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise _unauthorized("invalid_token", "Invalid token") from None
    now = clock.now()

    if claims["typ"] == "user":
        exp = claims.get("exp")
        if not isinstance(exp, int | float) or exp <= now.timestamp():
            raise _unauthorized("token_expired", "Session expired, log in again")
        if db.get(User, subject) is None:
            raise _unauthorized("invalid_token", "Invalid token")
        return Principal(user_id=subject)

    if claims["typ"] == "device":
        device = db.get(Device, subject)
        if device is None or device.revoked_at is not None:
            raise _unauthorized("device_revoked", "This device has been unpaired")
        if device.last_seen_at is None or now - device.last_seen_at > _LAST_SEEN_RESOLUTION:
            device.last_seen_at = now
            db.commit()
        return Principal(user_id=device.user_id, device=device)

    raise _unauthorized("invalid_token", "Invalid token")


AnyPrincipal = Annotated[Principal, Depends(get_principal)]


def require_user(principal: AnyPrincipal) -> Principal:
    if not principal.is_user:
        raise DomainError("forbidden", "Only the dashboard can do this", 403)
    return principal


def _require_device(kind: DeviceKind):
    def dependency(principal: AnyPrincipal) -> Device:
        if principal.device is None or principal.device.kind != kind:
            raise DomainError("forbidden", f"Only a paired {kind.value} device can do this", 403)
        return principal.device

    return dependency


UserPrincipal = Annotated[Principal, Depends(require_user)]
MacDevice = Annotated[Device, Depends(_require_device(DeviceKind.MAC_AGENT))]
AndroidDevice = Annotated[Device, Depends(_require_device(DeviceKind.ANDROID))]
