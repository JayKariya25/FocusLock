"""Thin HTTP client for the FocusLock backend (`/api/v1`)."""

from dataclasses import dataclass
from datetime import datetime

import httpx

from focuslock_agent import __version__


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code, self.message = status, code, message


class Unauthorized(ApiError):
    """Token invalid or device revoked — the Mac must be paired again."""


class Unavailable(Exception):
    """Backend unreachable (offline, DNS, timeout, 5xx). Minutes stay in the outbox."""


class ApiClient:
    def __init__(self, server_url: str, token: str | None = None, *,
                 transport: httpx.BaseTransport | None = None, timeout: float = 10.0) -> None:
        headers = {"User-Agent": f"focuslock-agent/{__version__}"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self._http = httpx.Client(base_url=server_url.rstrip("/") + "/api/v1", headers=headers,
                                  timeout=timeout, transport=transport)

    def close(self) -> None:
        self._http.close()

    def _call(self, method: str, path: str, **kw):
        try:
            resp = self._http.request(method, path, **kw)
        except httpx.HTTPError as exc:
            raise Unavailable(str(exc)) from exc
        if resp.status_code >= 500:
            raise Unavailable(f"server error {resp.status_code}")
        if resp.status_code >= 400:
            try:
                err = resp.json().get("error") or {}
            except ValueError:
                err = {}
            code = err.get("code", "http_error")
            message = err.get("message", resp.text[:200])
            cls = Unauthorized if resp.status_code == 401 else ApiError
            raise cls(resp.status_code, code, message)
        return resp.json() if resp.content else None

    def claim(self, code: str, device_name: str) -> dict:
        return self._call("POST", "/pairing/claim", json={"code": code, "device_name": device_name})

    def state(self) -> dict:
        return self._call("GET", "/state")

    def settings(self) -> dict:
        return self._call("GET", "/settings")

    def rules(self) -> list[dict]:
        return self._call("GET", "/rules")

    def heartbeat(self, minutes: list[dict]) -> dict:
        return self._call("POST", "/heartbeat", json={"minutes": minutes})


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


@dataclass(frozen=True)
class Bar:
    required: int
    done: int


@dataclass(frozen=True)
class Status:
    """The parts of GET /state the agent cares about."""

    server_time: datetime
    config_version: int
    day_status: str  # PENDING | ACTIVE | MET
    scheduled_start_at: datetime | None  # a start time set on the dashboard, if any
    ends_at: datetime
    locked: bool
    reason: str
    verified: int
    required: int
    debt: Bar
    target: Bar

    @classmethod
    def parse(cls, d: dict) -> "Status":
        p = d["progress"]
        return cls(
            server_time=_dt(d["server_time"]),
            config_version=d["config_version"],
            day_status=d["day"]["status"],
            scheduled_start_at=_dt(s) if (s := d["day"].get("scheduled_start_at")) else None,
            ends_at=_dt(d["day"]["ends_at"]),
            locked=d["lock"]["locked"],
            reason=d["lock"]["reason"],
            verified=p["verified_minutes"],
            required=p["required_minutes"],
            debt=Bar(p["debt"]["required_minutes"], p["debt"]["done_minutes"]),
            target=Bar(p["target"]["required_minutes"], p["target"]["done_minutes"]),
        )
