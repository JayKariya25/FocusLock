"""Anti-cheat classification of every editable setting (pure, no database).

A change that makes the lock *stricter* (or leaves it equal) applies immediately.
A change that *weakens* it is stored in pending_settings and applies from the next
study day, so it can never be used to escape the current day.
"""

from datetime import time
from enum import Enum, auto
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class Policy(Enum):
    HIGHER_IS_STRICTER = auto()
    LOWER_IS_STRICTER = auto()
    CLEARING_IS_STRICTER = auto()  # setting to None is stricter; any other change is weaker
    NEXT_DAY_ONLY = auto()         # structural: moves day boundaries, never applied mid-day


FIELD_POLICY: dict[str, Policy] = {
    "timezone": Policy.NEXT_DAY_ONLY,
    "day_reset_time": Policy.NEXT_DAY_ONLY,
    "late_heartbeat_grace_minutes": Policy.LOWER_IS_STRICTER,
    "daily_target_minutes": Policy.HIGHER_IS_STRICTER,
    "max_required_minutes": Policy.HIGHER_IS_STRICTER,
    "emergency_unlock_minutes": Policy.LOWER_IS_STRICTER,
    "otp_ttl_seconds": Policy.LOWER_IS_STRICTER,
    "otp_max_attempts": Policy.LOWER_IS_STRICTER,
    "otp_max_per_hour": Policy.LOWER_IS_STRICTER,
    "failsafe_minutes": Policy.HIGHER_IS_STRICTER,
    "face_sample_seconds": Policy.LOWER_IS_STRICTER,
    "face_presence_ratio": Policy.HIGHER_IS_STRICTER,
    "face_grace_seconds": Policy.LOWER_IS_STRICTER,
    "repeat_call_window_seconds": Policy.LOWER_IS_STRICTER,
    "repeat_call_threshold": Policy.HIGHER_IS_STRICTER,
    "payment_app_package": Policy.CLEARING_IS_STRICTER,
}

EDITABLE_FIELDS: tuple[str, ...] = tuple(FIELD_POLICY)
TIME_FIELDS = frozenset({"day_reset_time"})


def is_stricter_or_equal(field: str, current: Any, new: Any) -> bool:
    if current == new:
        return True
    match FIELD_POLICY[field]:
        case Policy.HIGHER_IS_STRICTER:
            return new > current
        case Policy.LOWER_IS_STRICTER:
            return new < current
        case Policy.CLEARING_IS_STRICTER:
            return new is None
        case Policy.NEXT_DAY_ONLY:
            return False


def encode(field: str, value: Any) -> Any:
    if field in TIME_FIELDS:
        return value.strftime("%H:%M")
    return value


def decode(field: str, raw: Any) -> Any:
    if field in TIME_FIELDS:
        return time.fromisoformat(raw)
    return raw


def validate(values: dict[str, Any]) -> list[str]:
    """Cross-field rules for a complete set of setting values."""
    errors: list[str] = []
    if values["daily_target_minutes"] > values["max_required_minutes"]:
        errors.append("daily_target_minutes must not exceed max_required_minutes")
    try:
        ZoneInfo(values["timezone"])
    except (ZoneInfoNotFoundError, ValueError):
        errors.append(f"unknown timezone {values['timezone']!r}")
    return errors
