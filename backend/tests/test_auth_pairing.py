from sqlalchemy import select

from app.models import PairingCode
from tests.conftest import PASSWORD
from tests.helpers import ist


def _login(client, username="jay", password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"username": username, "password": password})


def test_login(client, user):
    assert _login(client).status_code == 200
    assert _login(client, password="wrong password").status_code == 401
    assert _login(client, username="someone").status_code == 401


def test_user_token_expires(client, clock, user_headers):
    assert client.get("/api/v1/auth/me", headers=user_headers).json()["username"] == "jay"
    clock.set(ist(2026, 4, 1, 6, 1))                      # TTL (30 days in tests) + 1 min
    r = client.get("/api/v1/auth/me", headers=user_headers)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "token_expired"


def test_missing_or_garbage_token(client, user):
    assert client.get("/api/v1/state").status_code == 401
    assert client.get("/api/v1/state",
                      headers={"Authorization": "Bearer nope"}).status_code == 401


def test_pairing_flow(client, clock, user_headers, db):
    code = client.post("/api/v1/pairing/codes", json={"device_kind": "ANDROID"},
                       headers=user_headers).json()["code"]
    assert len(code) == 9 and code[4] == "-"
    assert db.scalars(select(PairingCode)).one().code_hmac != code   # stored hashed

    # Typing it lower-case without the dash still works
    r = client.post("/api/v1/pairing/claim",
                    json={"code": code.replace("-", "").lower(), "device_name": "Pixel"})
    assert r.status_code == 201
    assert r.json()["device"]["kind"] == "ANDROID"
    headers = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/api/v1/state", headers=headers).status_code == 200

    # single use
    r = client.post("/api/v1/pairing/claim", json={"code": code, "device_name": "Other"})
    assert r.status_code == 400


def test_pairing_code_expires(client, clock, user_headers):
    code = client.post("/api/v1/pairing/codes", json={"device_kind": "MAC_AGENT"},
                       headers=user_headers).json()["code"]
    clock.set(ist(2026, 3, 2, 6, 10))
    r = client.post("/api/v1/pairing/claim", json={"code": code, "device_name": "Mac"})
    assert r.status_code == 400


def test_devices_cannot_use_dashboard_endpoints(api):
    assert api.client.post("/api/v1/days/current/start", headers=api.android).status_code == 403
    assert api.client.post("/api/v1/pairing/codes", json={"device_kind": "ANDROID"},
                           headers=api.mac).status_code == 403


def test_revoked_device_is_locked_out(api):
    devices = api.client.get("/api/v1/devices", headers=api.user).json()
    android = next(d for d in devices if d["kind"] == "ANDROID")
    r = api.client.delete(f"/api/v1/devices/{android['id']}", headers=api.user)
    assert r.json()["revoked_at"] is not None
    r = api.client.get("/api/v1/state", headers=api.android)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "device_revoked"
