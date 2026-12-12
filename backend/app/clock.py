"""Single source of "now" so that day boundaries, OTP expiry and token expiry are
all testable with a frozen clock (tests override the get_clock dependency)."""

from datetime import UTC, datetime


class Clock:
    def now(self) -> datetime:
        return datetime.now(UTC)


_system_clock = Clock()


def get_clock() -> Clock:
    return _system_clock
