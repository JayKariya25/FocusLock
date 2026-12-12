from datetime import date, time
from typing import Annotated, Any, Self

from pydantic import AfterValidator, Field, model_validator

from app.models import RuleAction, RuleKind
from app.schemas.common import ApiModel, InputModel
from app.services.rules import RuleState


def _whole_minute(value: time) -> time:
    if value.tzinfo is not None:
        raise ValueError("use a local wall-clock time without timezone")
    return value.replace(second=0, microsecond=0)


WallTime = Annotated[time, AfterValidator(_whole_minute)]
AndroidPackage = Annotated[
    str, Field(max_length=255, pattern=r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$")
]


class SettingsValues(ApiModel):
    timezone: str
    day_reset_time: time
    auto_start_time: time
    late_heartbeat_grace_minutes: int
    daily_target_minutes: int
    max_required_minutes: int
    emergency_unlock_minutes: int
    otp_ttl_seconds: int
    otp_max_attempts: int
    otp_max_per_hour: int
    failsafe_minutes: int
    face_sample_seconds: int
    face_presence_ratio: float
    face_grace_seconds: int
    repeat_call_window_seconds: int
    repeat_call_threshold: int
    payment_app_package: str | None


class SettingsPatch(InputModel):
    """Partial update. Field bounds are hard limits; whether a change applies now or from
    the next study day is decided by the anti-cheat policy."""

    timezone: str | None = Field(default=None, max_length=64)
    day_reset_time: WallTime | None = None
    auto_start_time: WallTime | None = None
    late_heartbeat_grace_minutes: int | None = Field(default=None, ge=0, le=60)
    daily_target_minutes: int | None = Field(default=None, ge=30, le=1440)
    max_required_minutes: int | None = Field(default=None, ge=60, le=1440)
    emergency_unlock_minutes: int | None = Field(default=None, ge=5, le=120)
    otp_ttl_seconds: int | None = Field(default=None, ge=60, le=900)
    otp_max_attempts: int | None = Field(default=None, ge=1, le=10)
    otp_max_per_hour: int | None = Field(default=None, ge=1, le=10)
    failsafe_minutes: int | None = Field(default=None, ge=120, le=180)
    face_sample_seconds: int | None = Field(default=None, ge=5, le=10)
    face_presence_ratio: float | None = Field(default=None, gt=0, le=1)
    face_grace_seconds: int | None = Field(default=None, ge=0, le=300)
    repeat_call_window_seconds: int | None = Field(default=None, ge=60, le=900)
    repeat_call_threshold: int | None = Field(default=None, ge=2, le=3)
    payment_app_package: AndroidPackage | None = None

    @model_validator(mode="after")
    def _no_null_except_payment_app(self) -> Self:
        for name in self.model_fields_set:
            if getattr(self, name) is None and name != "payment_app_package":
                raise ValueError(f"{name} cannot be null")
        return self

    def changes(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in self.model_fields_set}


class PendingChangeOut(ApiModel):
    field: str
    value: Any
    effective_date: date


class SettingsOut(ApiModel):
    config_version: int
    values: SettingsValues
    pending: list[PendingChangeOut] = []


class SettingsUpdateOut(SettingsOut):
    applied_now: list[str]
    deferred: dict[str, date]


class RuleIn(InputModel):
    kind: RuleKind
    action: RuleAction
    pattern: str = Field(min_length=1, max_length=255)


class RuleOut(ApiModel):
    id: int
    kind: RuleKind
    action: RuleAction
    pattern: str
    active_from: date
    active_until: date | None
    state: RuleState
