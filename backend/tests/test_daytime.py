"""Pure requirement / boundary math — no database."""

from datetime import date, time

import pytest

from app.services.daytime import (
    auto_start_instant,
    compute_requirement,
    offset_after_reset,
    split_progress,
    study_date_for,
)
from app.services.settings_policy import is_stricter_or_equal
from tests.helpers import IST, ist

RESET = time(5, 0)


@pytest.mark.parametrize(("instant", "expected"), [
    (ist(2026, 3, 3, 4, 59), date(2026, 3, 2)),   # before reset → previous study day
    (ist(2026, 3, 3, 5, 0), date(2026, 3, 3)),
    (ist(2026, 3, 3, 23, 59), date(2026, 3, 3)),
])
def test_study_date_for(instant, expected):
    assert study_date_for(instant, RESET, IST) == expected


@pytest.mark.parametrize(("target", "debt", "cap", "expected"), [
    (420, 0, 600, (420, 0, 0, 420)),
    (420, 100, 600, (420, 100, 0, 520)),
    (420, 300, 600, (420, 180, 120, 600)),   # cap trims debt, target owed in full
    (420, 5000, 600, (420, 180, 4820, 600)),
    (600, 50, 600, (600, 0, 50, 600)),
])
def test_compute_requirement_caps_debt(target, debt, cap, expected):
    req = compute_requirement(target, debt, cap)
    assert (req.target, req.debt, req.written_off, req.required) == expected


@pytest.mark.parametrize(("verified", "expected"), [
    (0, (0, 0)),
    (100, (100, 0)),      # still paying yesterday's debt
    (250, (180, 70)),     # debt done, 70 toward today
    (900, (180, 420)),    # overflow is not shown as extra progress
])
def test_split_progress_pays_debt_first(verified, expected):
    assert split_progress(verified, debt_required=180, target_required=420) == expected


def test_auto_start_relative_to_reset():
    assert offset_after_reset(time(8, 0), RESET) == 180
    assert offset_after_reset(time(2, 0), RESET) == 21 * 60
    assert auto_start_instant(date(2026, 3, 2), RESET, time(8, 0), IST) == ist(2026, 3, 2, 8)
    # an "after midnight" auto start belongs to the next calendar date
    assert auto_start_instant(date(2026, 3, 2), RESET, time(2, 0), IST) == ist(2026, 3, 3, 2)


@pytest.mark.parametrize(("field", "current", "new", "stricter"), [
    ("daily_target_minutes", 420, 480, True),
    ("daily_target_minutes", 420, 300, False),
    ("max_required_minutes", 600, 500, False),
    ("emergency_unlock_minutes", 30, 60, False),
    ("failsafe_minutes", 180, 120, False),
    ("otp_max_per_hour", 3, 5, False),
    ("face_presence_ratio", 0.7, 0.8, True),
    ("auto_start_time", time(8), time(7), True),
    ("auto_start_time", time(8), time(10), False),
    ("payment_app_package", "com.a.pay", None, True),
    ("payment_app_package", None, "com.a.pay", False),
    ("timezone", "Asia/Kolkata", "Asia/Dubai", False),
    ("daily_target_minutes", 420, 420, True),   # equal is never deferred
])
def test_policy_classification(field, current, new, stricter):
    assert is_stricter_or_equal(field, current, new, day_reset=RESET) is stricter
