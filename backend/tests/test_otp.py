"""Emergency unlock: reason → OTP → temporary window; hashing, expiry, attempts, rate limit."""

from sqlalchemy import select

from app.models import Otp
from tests.helpers import ist, parse


def _locked_at_nine(api):
    api.at(ist(2026, 3, 2, 7, 0)).start()
    api.at(ist(2026, 3, 2, 9, 0))


def _wrong(code: str) -> str:
    return "111111" if code != "111111" else "222222"


def test_emergency_unlock_flow(api):
    _locked_at_nine(api)
    r = api.request_otp()
    assert r.status_code == 201, r.text
    code = r.json()["code"]
    assert len(code) == 6 and code.isdigit()
    assert parse(r.json()["expires_at"]) == ist(2026, 3, 2, 9, 5)

    r = api.redeem(code)
    assert r.status_code == 200, r.text
    lock = r.json()["lock"]
    assert lock["reason"] == "EMERGENCY_UNLOCK"
    assert parse(lock["unlocked_until"]) == ist(2026, 3, 2, 9, 30)

    assert api.at(ist(2026, 3, 2, 9, 29)).state()["lock"]["locked"] is False
    s = api.at(ist(2026, 3, 2, 9, 30)).state()
    assert s["lock"]["reason"] == "STUDY_REQUIRED"          # relocked
    assert s["progress"]["remaining_minutes"] == 420        # time still owed

    [event] = api.client.get("/api/v1/unlock-events", headers=api.user).json()
    assert event["type"] == "EMERGENCY"
    assert event["reason"] == "Need to call the bank about a blocked card"
    assert parse(event["ends_at"]) - parse(event["started_at"]) == ist(2026, 3, 2, 9, 30) - ist(
        2026, 3, 2, 9, 0)


def test_code_is_single_use(api):
    _locked_at_nine(api)
    code = api.request_otp().json()["code"]
    assert api.redeem(code).status_code == 200
    r = api.at(ist(2026, 3, 2, 9, 40)).redeem(code)
    assert r.json()["error"]["code"] == "no_active_otp"


def test_code_expires_after_five_minutes(api):
    _locked_at_nine(api)
    code = api.request_otp().json()["code"]
    r = api.at(ist(2026, 3, 2, 9, 5)).redeem(code)
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "no_active_otp"


def test_five_wrong_attempts_burn_the_code(api):
    _locked_at_nine(api)
    code = api.request_otp().json()["code"]
    lefts = [api.redeem(_wrong(code)).json()["error"]["attempts_left"] for _ in range(5)]
    assert lefts == [4, 3, 2, 1, 0]
    r = api.redeem(code)                                   # even the right code now fails
    assert r.json()["error"]["code"] == "no_active_otp"
    assert api.state()["lock"]["locked"] is True


def test_new_code_invalidates_previous(api):
    _locked_at_nine(api)
    first = api.request_otp().json()["code"]
    second = api.request_otp().json()["code"]
    if first != second:
        assert api.redeem(first).json()["error"]["code"] == "invalid_code"
    assert api.redeem(second).status_code == 200


def test_rate_limit_three_per_hour(api):
    _locked_at_nine(api)
    for _ in range(3):
        assert api.request_otp().status_code == 201
    r = api.request_otp()
    assert r.status_code == 429
    assert r.headers["Retry-After"] == "3601"
    assert api.at(ist(2026, 3, 2, 10, 0, 1)).request_otp().status_code == 201


def test_codes_are_stored_hashed(api, db):
    _locked_at_nine(api)
    code = api.request_otp().json()["code"]
    stored = db.scalars(select(Otp)).one()
    assert code not in stored.code_hmac
    assert len(stored.code_hmac) == 64


def test_reason_must_be_at_least_20_characters(api):
    _locked_at_nine(api)
    assert api.request_otp("need phone").status_code == 422
    assert api.request_otp("   padded short   ").status_code == 422


def test_no_otp_when_phone_is_not_locked(api):
    r = api.request_otp()                                   # 06:00, day not started, no debt
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "not_locked"


def test_only_the_phone_can_redeem(api):
    _locked_at_nine(api)
    code = api.request_otp().json()["code"]
    assert api.redeem(code, headers=api.mac).status_code == 403
    assert api.redeem(code, headers=api.user).status_code == 403
    assert api.redeem("12345").status_code == 422


def test_deferred_longer_window_does_not_apply_today(api):
    api.patch_settings(emergency_unlock_minutes=60)        # weakening → tomorrow
    _locked_at_nine(api)
    code = api.request_otp().json()["code"]
    lock = api.redeem(code).json()["lock"]
    assert parse(lock["unlocked_until"]) == ist(2026, 3, 2, 9, 30)


def test_stricter_ttl_applies_immediately(api):
    api.patch_settings(otp_ttl_seconds=120)
    _locked_at_nine(api)
    assert parse(api.request_otp().json()["expires_at"]) == ist(2026, 3, 2, 9, 2)
