"""The monthly report (spec 4.8)."""

import uuid
from datetime import timedelta

import pytest

from tests.helpers import iso, ist

REPORT = "/api/v1/reports/monthly"


def _report(api, month: str | None = None, headers: dict | None = None) -> dict:
    r = api.client.get(REPORT, params={"month": month} if month else None,
                       headers=headers or api.user)
    assert r.status_code == 200, r.text
    return r.json()


def _browse(api, first_minute, count: int, domain: str):
    minutes = [
        {"minute_ts": iso(first_minute + timedelta(minutes=i)), "face_ratio": 90,
         "app_bundle_id": "com.google.Chrome", "app_name": "Google Chrome", "domain": domain}
        for i in range(count)
    ]
    r = api.client.post("/api/v1/heartbeat", json={"minutes": minutes}, headers=api.mac)
    assert r.status_code == 200, r.text


@pytest.fixture
def three_days(api):
    """Fri 27 Feb met (7 h), Sat 28 Feb 1 h short, Sun 1 Mar nothing; now Mon 2 Mar 07:40."""
    api.at(ist(2026, 2, 27, 6, 0)).start()
    api.at(ist(2026, 2, 27, 13, 1)).study(ist(2026, 2, 27, 6, 0), 420)
    api.at(ist(2026, 2, 28, 6, 0)).start()
    api.at(ist(2026, 2, 28, 12, 1)).study(ist(2026, 2, 28, 6, 0), 300)
    _browse(api, ist(2026, 2, 28, 11, 0), 60, "leetcode.com")
    api.at(ist(2026, 3, 2, 6, 0)).start()
    api.at(ist(2026, 3, 2, 7, 41)).study(ist(2026, 3, 2, 6, 0), 100)
    return api


def test_past_month(three_days):
    r = _report(three_days, "2026-02")
    assert r["month"] == "2026-02"
    assert r["current_month"] == "2026-03"
    assert r["first_month"] == "2026-02"
    assert r["timezone"] == "Asia/Kolkata"
    assert r["study"] == {
        "total_verified_minutes": 780, "finished_days": 2, "daily_average_minutes": 390,
        "best_day": {"study_date": "2026-02-27", "verified_minutes": 420},
        "worst_day": {"study_date": "2026-02-28", "verified_minutes": 360},
    }
    assert r["target"] == {"met_days": 1, "missed_days": 1}
    assert r["debt"] == {
        "times_carried_over": 1, "new_debt_minutes": 60, "paid_back_minutes": 0,
        "written_off_minutes": 0, "owed_minutes": 60, "owed_is_current": False,
    }
    assert [d["study_date"] for d in r["days"]] == ["2026-02-27", "2026-02-28"]
    assert all(d["finished"] for d in r["days"])
    assert r["top_activities"] == [
        {"label": "Code", "kind": "APP", "minutes": 720},
        {"label": "leetcode.com", "kind": "DOMAIN", "minutes": 60},
    ]


def test_current_month_counts_new_debt_once(three_days):
    r = _report(three_days)  # defaults to the current month
    assert r["month"] == "2026-03"
    # 1 Mar is finished (missed, 0 h); today (2 Mar) isn't, so it's not in the average.
    assert r["study"]["finished_days"] == 1
    assert r["study"]["daily_average_minutes"] == 0
    assert r["study"]["worst_day"] == {"study_date": "2026-03-01", "verified_minutes": 0}
    assert r["study"]["total_verified_minutes"] == 100  # today's minutes still count here
    assert r["target"] == {"met_days": 0, "missed_days": 1}
    # 1 Mar ended 8 h short: 1 h left over from Feb + 7 h new. Only the 7 h is new.
    # 2 Mar: the 10 h cap leaves room for 3 h of that debt (5 h written off); 100 min paid.
    assert r["debt"] == {
        "times_carried_over": 1, "new_debt_minutes": 420, "paid_back_minutes": 100,
        "written_off_minutes": 300, "owed_minutes": 80, "owed_is_current": True,
    }
    today = r["days"][-1]
    assert today["study_date"] == "2026-03-02"
    assert today["finished"] is False
    assert today["status"] == "ACTIVE"


def test_unlocks_and_calls_land_in_their_month(api):
    api.at(ist(2026, 2, 27, 6, 0)).start()
    code = api.request_otp("Bank called about a blocked debit card").json()["code"]
    assert api.redeem(code).status_code == 200
    late = ist(2026, 3, 1, 3, 0)  # before the 05:00 reset: still the study day of 28 Feb
    events = {
        "failsafe_unlocks": [
            {"client_event_id": str(uuid.uuid4()), "started_at": iso(ist(2026, 2, 28, 9, 0)),
             "ended_at": iso(ist(2026, 2, 28, 10, 0))},
            {"client_event_id": str(uuid.uuid4()), "started_at": iso(ist(2026, 3, 1, 6, 0))},
        ],
        "calls": [
            _call(ist(2026, 2, 27, 9, 0), "INCOMING", "REJECTED"),
            _call(ist(2026, 2, 27, 9, 1), "INCOMING", "REJECTED"),
            _call(ist(2026, 2, 27, 9, 2), "INCOMING", "RANG_THROUGH"),
            _call(ist(2026, 2, 27, 9, 3), "OUTGOING", "REJECTED"),
            _call(ist(2026, 2, 27, 9, 4), "OUTGOING", "RANG_THROUGH"),
            _call(ist(2026, 2, 27, 9, 5), "OUTGOING", "EMERGENCY_SERVICE"),
            _call(late, "INCOMING", "EMERGENCY_SERVICE"),
            _call(ist(2026, 3, 1, 5, 30), "INCOMING", "REJECTED"),  # March
        ],
    }
    api.at(ist(2026, 3, 1, 7, 0))
    r = api.client.post("/api/v1/events/sync", json=events, headers=api.android)
    assert r.status_code == 200, r.text

    feb = _report(api, "2026-02")
    assert feb["emergency_unlocks"]["count"] == 1
    [emergency] = feb["emergency_unlocks"]["events"]
    assert emergency["reason"] == "Bank called about a blocked debit card"
    assert emergency["ends_at"] is not None
    assert feb["failsafe_unlocks"]["count"] == 1
    assert feb["calls"] == {
        "blocked_total": 3, "incoming_silenced": 2, "outgoing_blocked": 1,
        "contacts_rang_through": 1, "contacts_called": 1, "emergency_services": 2,
    }
    first = feb["days"][0]
    assert (first["study_date"], first["emergency_unlocks"]) == ("2026-02-27", 1)
    assert feb["days"][1]["failsafe_unlocks"] == 1

    march = _report(api)
    assert march["month"] == "2026-03"
    assert march["failsafe_unlocks"]["count"] == 1
    assert march["calls"]["incoming_silenced"] == 1


def test_months_without_days_are_empty(api):
    api.state()
    r = _report(api, "2025-12")
    assert r["days"] == [] and r["top_activities"] == []
    assert r["study"]["daily_average_minutes"] is None
    assert r["study"]["best_day"] is None
    assert r["debt"]["owed_minutes"] == 0


def test_who_can_read_it(api):
    api.state()
    assert api.client.get(REPORT, headers=api.android).status_code == 200
    assert api.client.get(REPORT, headers=api.mac).status_code == 403
    assert api.client.get(REPORT).status_code == 401
    assert api.client.get(REPORT, params={"month": "2026-13"},
                          headers=api.user).status_code == 422
    future = api.client.get(REPORT, params={"month": "2026-04"}, headers=api.user)
    assert future.status_code == 400
    assert future.json()["error"]["code"] == "future_month"


def _call(when, direction, outcome):
    return {"client_event_id": str(uuid.uuid4()), "occurred_at": iso(when),
            "direction": direction, "outcome": outcome, "phone_number": None}
