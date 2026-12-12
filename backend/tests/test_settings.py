"""Anti-cheat: weakening changes wait for the next study day; stricter ones apply now."""

import pytest

from tests.helpers import ist, parse

NEXT_DAY = "2026-03-03"
AFTER_ROLLOVER = ist(2026, 3, 3, 5, 16)


def test_lowering_target_is_deferred_to_next_day(api):
    r = api.patch_settings(daily_target_minutes=300)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["applied_now"] == []
    assert body["deferred"] == {"daily_target_minutes": NEXT_DAY}
    assert body["values"]["daily_target_minutes"] == 420
    assert body["pending"] == [
        {"field": "daily_target_minutes", "value": 300, "effective_date": NEXT_DAY}
    ]
    assert api.state()["progress"]["required_minutes"] == 420   # today unchanged

    s = api.at(AFTER_ROLLOVER).state()
    assert s["progress"]["target"]["required_minutes"] == 300
    settings = api.settings()
    assert settings["values"]["daily_target_minutes"] == 300
    assert settings["pending"] == []


def test_raising_target_applies_to_today_immediately(api):
    api.at(ist(2026, 3, 2, 7, 0)).start()
    r = api.patch_settings(daily_target_minutes=480)
    assert r.json()["applied_now"] == ["daily_target_minutes"]
    s = api.state()
    assert s["progress"]["required_minutes"] == 480
    assert s["progress"]["target"]["required_minutes"] == 480


def test_raising_target_after_met_does_not_relock_today(api):
    api.at(ist(2026, 3, 2, 7, 0)).start()
    api.at(ist(2026, 3, 2, 14, 0)).study(ist(2026, 3, 2, 7, 0), 420)
    api.patch_settings(daily_target_minutes=480)
    assert api.state()["lock"]["reason"] == "TARGET_MET"
    assert api.at(ist(2026, 3, 3, 6, 0)).state()["progress"]["required_minutes"] == 480


def test_stricter_value_cancels_pending_weakening(api):
    api.patch_settings(daily_target_minutes=300)
    r = api.patch_settings(daily_target_minutes=450).json()
    assert r["applied_now"] == ["daily_target_minutes"]
    assert r["pending"] == []
    assert r["values"]["daily_target_minutes"] == 450


def test_setting_back_to_current_value_cancels_pending(api):
    api.patch_settings(emergency_unlock_minutes=60)
    r = api.patch_settings(emergency_unlock_minutes=30).json()
    assert r["pending"] == []


@pytest.mark.parametrize(("field", "value"), [
    ("max_required_minutes", 500),          # lower cap
    ("emergency_unlock_minutes", 60),       # longer window
    ("failsafe_minutes", 120),              # shorter failsafe
    ("otp_max_per_hour", 5),                # more OTPs
    ("otp_max_attempts", 8),
    ("otp_ttl_seconds", 600),
    ("face_presence_ratio", 0.5),
    ("face_grace_seconds", 240),
    ("repeat_call_window_seconds", 600),
    ("auto_start_time", "10:00"),           # later auto-start = longer free morning
    ("late_heartbeat_grace_minutes", 30),
    ("payment_app_package", "com.example.pay"),
    ("timezone", "Asia/Dubai"),             # structural
    ("day_reset_time", "04:00"),            # structural
])
def test_weakening_changes_are_deferred(api, field, value):
    before = api.settings()["values"][field]
    r = api.patch_settings(**{field: value})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["deferred"] == {field: NEXT_DAY}
    assert body["values"][field] == before


@pytest.mark.parametrize(("field", "value", "expected"), [
    ("max_required_minutes", 720, 720),
    ("emergency_unlock_minutes", 15, 15),
    ("otp_max_per_hour", 2, 2),
    ("otp_max_attempts", 3, 3),
    ("otp_ttl_seconds", 120, 120),
    ("face_presence_ratio", 0.8, 0.8),
    ("repeat_call_threshold", 3, 3),
    ("auto_start_time", "07:00", "07:00:00"),
    ("late_heartbeat_grace_minutes", 10, 10),
])
def test_stricter_changes_apply_immediately(api, field, value, expected):
    r = api.patch_settings(**{field: value}).json()
    assert r["applied_now"] == [field]
    assert r["values"][field] == expected


def test_shorter_failsafe_then_back_to_longer(api):
    api.patch_settings(failsafe_minutes=120)
    api.at(AFTER_ROLLOVER)
    assert api.settings()["values"]["failsafe_minutes"] == 120
    assert api.patch_settings(failsafe_minutes=180).json()["applied_now"] == ["failsafe_minutes"]


def test_mixed_patch_splits_immediate_and_deferred(api):
    r = api.patch_settings(daily_target_minutes=480, emergency_unlock_minutes=60).json()
    assert r["applied_now"] == ["daily_target_minutes"]
    assert r["deferred"] == {"emergency_unlock_minutes": NEXT_DAY}


def test_config_version_moves_only_on_effective_changes(api):
    v0 = api.settings()["config_version"]
    api.patch_settings(daily_target_minutes=300)              # deferred
    assert api.settings()["config_version"] == v0
    api.patch_settings(emergency_unlock_minutes=15)           # immediate
    assert api.settings()["config_version"] == v0 + 1


def test_devices_only_see_effective_values(api):
    api.patch_settings(daily_target_minutes=300)
    seen_by_mac = api.settings(headers=api.mac)
    assert seen_by_mac["values"]["daily_target_minutes"] == 420
    assert seen_by_mac["pending"] == []


def test_only_dashboard_can_edit_settings(api):
    r = api.client.patch("/api/v1/settings", json={"daily_target_minutes": 480},
                         headers=api.android)
    assert r.status_code == 403


def test_earlier_auto_start_applies_to_todays_pending_day(api):
    api.patch_settings(auto_start_time="06:30")
    assert parse(api.state()["day"]["auto_start_at"]) == ist(2026, 3, 2, 6, 30)
    assert api.at(ist(2026, 3, 2, 6, 30)).state()["day"]["status"] == "ACTIVE"


def test_reset_time_change_moves_boundary_from_next_day(api):
    api.patch_settings(day_reset_time="04:00")
    assert parse(api.state()["day"]["ends_at"]) == ist(2026, 3, 3, 5, 0)   # today untouched
    s = api.at(AFTER_ROLLOVER).state()
    assert parse(s["day"]["starts_at"]) == ist(2026, 3, 3, 5, 0)
    assert parse(s["day"]["ends_at"]) == ist(2026, 3, 4, 4, 0)


@pytest.mark.parametrize(("changes", "code"), [
    ({"daily_target_minutes": 700}, 422),                     # above cap (600)
    ({"max_required_minutes": 400}, 422),                     # pending cap below target
    ({"auto_start_time": "05:10"}, 422),                      # inside the 15-min grace
    ({"failsafe_minutes": 100}, 422),                         # outside 120–180
    ({"repeat_call_threshold": 4}, 422),
    ({"daily_target_minutes": None}, 422),                    # null not allowed
    ({"timezone": "Mars/Olympus"}, 422),
    ({"payment_app_package": "not a package"}, 422),
    ({"unknown_field": 1}, 422),
])
def test_invalid_settings_rejected(api, changes, code):
    assert api.patch_settings(**changes).status_code == code


def test_clearing_payment_app_is_immediate(api):
    api.patch_settings(payment_app_package="com.example.pay")
    api.at(AFTER_ROLLOVER)
    assert api.settings()["values"]["payment_app_package"] == "com.example.pay"
    r = api.patch_settings(payment_app_package=None).json()
    assert r["applied_now"] == ["payment_app_package"]
    assert r["values"]["payment_app_package"] is None
