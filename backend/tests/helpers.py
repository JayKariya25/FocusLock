from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from app.clock import Clock

IST = ZoneInfo("Asia/Kolkata")


def ist(year: int, month: int, day: int, hour: int = 0, minute: int = 0, second: int = 0):
    """A wall-clock time in India, as a UTC instant."""
    return datetime(year, month, day, hour, minute, second, tzinfo=IST).astimezone(UTC)


def iso(dt: datetime) -> str:
    return dt.isoformat()


def parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


class FrozenClock(Clock):
    def __init__(self, now: datetime) -> None:
        self._now = now

    def now(self) -> datetime:
        return self._now

    def set(self, now: datetime) -> None:
        self._now = now


class Api:
    """Thin wrapper so tests read like the user's day."""

    def __init__(self, client: TestClient, clock: FrozenClock, user: dict, mac: dict,
                 android: dict) -> None:
        self.client, self.clock = client, clock
        self.user, self.mac, self.android = user, mac, android

    def at(self, when: datetime) -> "Api":
        self.clock.set(when)
        return self

    def state(self, headers: dict | None = None) -> dict[str, Any]:
        r = self.client.get("/api/v1/state", headers=headers or self.user)
        assert r.status_code == 200, r.text
        return r.json()

    def start(self):
        return self.client.post("/api/v1/days/current/start", headers=self.user)

    def study(self, first_minute: datetime, count: int, *, face: int = 90,
              headers: dict | None = None):
        minutes = [
            {"minute_ts": iso(first_minute + timedelta(minutes=i)), "face_ratio": face,
             "app_bundle_id": "com.microsoft.VSCode", "app_name": "Code"}
            for i in range(count)
        ]
        return self.client.post("/api/v1/heartbeat", json={"minutes": minutes},
                                headers=headers or self.mac)

    def days(self) -> list[dict[str, Any]]:
        r = self.client.get("/api/v1/days", headers=self.user)
        assert r.status_code == 200, r.text
        return r.json()

    def day(self, date_str: str) -> dict[str, Any]:
        return next(d for d in self.days() if d["study_date"] == date_str)

    def patch_settings(self, **changes):
        return self.client.patch("/api/v1/settings", json=changes, headers=self.user)

    def settings(self, headers: dict | None = None) -> dict[str, Any]:
        r = self.client.get("/api/v1/settings", headers=headers or self.user)
        assert r.status_code == 200, r.text
        return r.json()

    def request_otp(self, reason: str = "Need to call the bank about a blocked card"):
        return self.client.post("/api/v1/emergency/otp", json={"reason": reason},
                                headers=self.user)

    def redeem(self, code: str, headers: dict | None = None):
        return self.client.post("/api/v1/emergency/redeem", json={"code": code},
                                headers=headers or self.android)
