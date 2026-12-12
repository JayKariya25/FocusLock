from datetime import datetime

from pydantic import Field

from app.models import DeviceKind
from app.schemas.common import ApiModel, InputModel


class LoginIn(InputModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class TokenOut(ApiModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime


class MeOut(ApiModel):
    id: int
    username: str


class PairingCodeIn(InputModel):
    device_kind: DeviceKind


class PairingCodeOut(ApiModel):
    code: str
    expires_at: datetime
    device_kind: DeviceKind


class PairingClaimIn(InputModel):
    code: str = Field(min_length=8, max_length=16)
    device_name: str = Field(min_length=1, max_length=100)


class DeviceOut(ApiModel):
    id: int
    kind: DeviceKind
    name: str
    created_at: datetime
    last_seen_at: datetime | None
    revoked_at: datetime | None


class PairingClaimOut(ApiModel):
    device: DeviceOut
    token: str
