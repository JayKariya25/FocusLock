import uuid
from datetime import datetime

from pydantic import Field

from app.models import CallDirection, CallOutcome, UnlockType
from app.schemas.common import ApiModel, InputModel, UtcDatetime
from app.schemas.settings import WallTime
from app.schemas.status import StatusOut

# --- heartbeat -----------------------------------------------------------------


class MinuteIn(InputModel):
    minute_ts: UtcDatetime
    face_ratio: int = Field(ge=0, le=100)
    app_bundle_id: str | None = Field(default=None, max_length=255)
    app_name: str | None = Field(default=None, max_length=255)
    domain: str | None = Field(default=None, max_length=255)


class HeartbeatIn(InputModel):
    # One day of minutes at most per request (an agent catching up after an outage).
    minutes: list[MinuteIn] = Field(default_factory=list, max_length=1440)


class HeartbeatOut(ApiModel):
    accepted: int
    duplicates: int
    not_counted: int
    rejected: int
    status: StatusOut


# --- tasks -----------------------------------------------------------------------


class ScheduleStartIn(InputModel):
    time: WallTime  # local wall-clock time; before the day reset means the next morning


class TaskIn(InputModel):
    title: str = Field(min_length=1, max_length=200)
    position: int = Field(default=0, ge=0, le=1000)


class TaskPatch(InputModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    done: bool | None = None
    position: int | None = Field(default=None, ge=0, le=1000)


class TaskOut(ApiModel):
    id: int
    title: str
    done: bool
    position: int


# --- emergency unlock -------------------------------------------------------------


class OtpRequestIn(InputModel):
    reason: str = Field(min_length=20, max_length=1000)


class OtpOut(ApiModel):
    code: str
    expires_at: datetime
    max_attempts: int


class OtpRedeemIn(InputModel):
    code: str = Field(pattern=r"^\d{6}$")


class UnlockEventOut(ApiModel):
    id: int
    type: UnlockType
    reason: str | None
    started_at: datetime
    ends_at: datetime | None
    device_id: int | None
    study_day_id: int | None


# --- offline event sync ------------------------------------------------------------


class FailsafeIn(InputModel):
    client_event_id: uuid.UUID
    started_at: UtcDatetime
    ended_at: UtcDatetime | None = None


class CallIn(InputModel):
    client_event_id: uuid.UUID
    occurred_at: UtcDatetime
    direction: CallDirection
    outcome: CallOutcome
    phone_number: str | None = Field(default=None, max_length=32)


class EventSyncIn(InputModel):
    failsafe_unlocks: list[FailsafeIn] = Field(default_factory=list, max_length=500)
    calls: list[CallIn] = Field(default_factory=list, max_length=2000)


class CallEventOut(ApiModel):
    id: int
    occurred_at: datetime
    direction: CallDirection
    outcome: CallOutcome
    contact_id: int | None
    contact_name: str | None
    phone_number: str | None  # only for emergency contacts
    device_id: int | None


class EventSyncOut(ApiModel):
    failsafe_upserted: int
    calls_inserted: int
    calls_duplicate: int


# --- emergency contacts --------------------------------------------------------------


class ContactIn(InputModel):
    name: str = Field(min_length=1, max_length=100)
    phone_e164: str = Field(pattern=r"^\+[1-9][0-9]{6,14}$",
                            description="International format, e.g. +919812345678")


class ContactOut(ApiModel):
    id: int
    name: str
    phone_e164: str
