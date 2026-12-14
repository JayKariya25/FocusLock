"""In-memory stand-in for the backend, served through httpx.MockTransport."""

import json

import httpx

from focuslock_agent.api import ApiClient
from tests.helpers import status_json


class FakeBackend:
    def __init__(self) -> None:
        self.status = status_json()
        self.settings = {"face_sample_seconds": 8, "face_presence_ratio": 0.7,
                         "face_grace_seconds": 120}
        self.rules = [{"id": 1, "kind": "APP", "action": "ALLOW",
                       "pattern": "com.microsoft.VSCode", "active_from": "2026-12-12",
                       "active_until": None, "state": "ACTIVE"}]
        self.received: list[dict] = []
        self.calls: list[str] = []
        self.fail_with: int | Exception | None = None

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/api/v1")
        self.calls.append(f"{request.method} {path}")
        if isinstance(self.fail_with, Exception):
            raise self.fail_with
        if self.fail_with:
            code = {401: "device_revoked", 422: "validation_error"}.get(self.fail_with, "x")
            return httpx.Response(self.fail_with, json={"error": {"code": code, "message": code}})
        if path == "/state":
            return httpx.Response(200, json=self.status)
        if path == "/settings":
            return httpx.Response(200, json={"config_version": self.status["config_version"],
                                             "values": self.settings, "pending": []})
        if path == "/rules":
            return httpx.Response(200, json=self.rules)
        if path == "/heartbeat":
            minutes = json.loads(request.content)["minutes"]
            self.received += minutes
            return httpx.Response(200, json={"accepted": len(minutes), "duplicates": 0,
                                             "not_counted": 0, "rejected": 0,
                                             "status": self.status})
        if path == "/pairing/claim":
            body = json.loads(request.content)
            if body["code"] != "ABCD-EFGH":
                return httpx.Response(400, json={"error": {"code": "invalid_pairing_code",
                                                           "message": "Invalid code"}})
            return httpx.Response(201, json={"token": "device-jwt", "device": {
                "id": 7, "kind": "MAC_AGENT", "name": body["device_name"],
                "created_at": "2026-12-12T04:00:00Z", "last_seen_at": None,
                "revoked_at": None}})
        return httpx.Response(404, json={"error": {"code": "not_found", "message": path}})

    def client_factory(self):
        transport = httpx.MockTransport(self.handler)
        return lambda url, token=None: ApiClient(url, token, transport=transport)
