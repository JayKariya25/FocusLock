"""Scheduled start: a one-off start time for today or tomorrow, replacing the daily auto-start.

Jay's choices (2026-12-21): today or tomorrow only, never repeating; change or cancel freely
until it fires. The default clock is Monday 2 March, 06:00 IST.
"""

from tests.helpers import ist, parse

TODAY, TOMORROW = "2026-03-02", "2026-03-03"


def schedule(api, study_date, at, headers=None):
    return api.client.put(f"/api/v1/days/{study_date}/scheduled-start", json={"time": at},
                          headers=headers or api.user)


def cancel(api, study_date, headers=None):
    return api.client.delete(f"/api/v1/days/{study_date}/scheduled-start",
                             headers=headers or api.user)


def test_today_starts_at_the_set_time(api):
    r = schedule(api, TODAY, "10:00")
    assert r.status_code == 200, r.text
    assert parse(r.json()["day"]["scheduled_start_at"]) == ist(2026, 3, 2, 10, 0)
    assert r.json()["lock"]["reason"] == "NOT_STARTED"

    assert api.at(ist(2026, 3, 2, 9, 59)).state()["day"]["status"] == "PENDING"
    s = api.at(ist(2026, 3, 2, 10, 0)).state()
    assert (s["day"]["status"], s["day"]["start_source"]) == ("ACTIVE", "SCHEDULED")
    assert parse(s["day"]["started_at"]) == ist(2026, 3, 2, 10, 0)
    assert s["lock"]["reason"] == "STUDY_REQUIRED"

    # Minutes count from the scheduled time, even if nobody asked the server at 10:00 sharp.
    hb = api.at(ist(2026, 3, 2, 10, 30)).study(ist(2026, 3, 2, 9, 50), 40).json()
    assert (hb["accepted"], hb["not_counted"]) == (30, 10)


def test_start_fires_even_if_the_server_was_asleep(api):
    schedule(api, TODAY, "10:00")
    s = api.at(ist(2026, 3, 2, 15, 0)).state()
    assert parse(s["day"]["started_at"]) == ist(2026, 3, 2, 10, 0)
    # ...and a whole skipped day still started at its time before it was closed
    schedule(api, TOMORROW, "07:00")
    api.at(ist(2026, 3, 4, 6, 0)).state()
    day = api.day(TOMORROW)
    assert (day["start_source"], parse(day["started_at"])) == ("SCHEDULED", ist(2026, 3, 3, 7))


def test_change_and_cancel_until_it_fires(api):
    schedule(api, TODAY, "10:00")
    later = schedule(api, TODAY, "11:30").json()           # moving it later is fine
    assert parse(later["day"]["scheduled_start_at"]) == ist(2026, 3, 2, 11, 30)

    r = cancel(api, TODAY)
    assert r.status_code == 200
    assert r.json()["day"]["scheduled_start_at"] is None
    assert api.at(ist(2026, 3, 2, 12, 0)).state()["day"]["status"] == "PENDING"

    schedule(api, TODAY, "13:00")
    api.at(ist(2026, 3, 2, 13, 0))
    r = cancel(api, TODAY)                                # too late: it has started
    assert (r.status_code, r.json()["error"]["code"]) == (409, "day_already_started")
    r = schedule(api, TODAY, "15:00")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "day_already_started")


def test_tomorrow_is_kept_until_the_day_opens(api):
    r = schedule(api, TOMORROW, "07:00").json()
    assert parse(r["tomorrow_start_at"]) == ist(2026, 3, 3, 7, 0)
    assert r["day"]["scheduled_start_at"] is None          # today is unaffected

    # Allowed whatever today is doing, e.g. after starting today manually.
    api.start()
    r = schedule(api, TOMORROW, "06:30").json()
    assert parse(r["tomorrow_start_at"]) == ist(2026, 3, 3, 6, 30)

    s = api.at(ist(2026, 3, 3, 5, 16)).state()             # tomorrow opens
    assert s["day"]["study_date"] == TOMORROW
    assert parse(s["day"]["scheduled_start_at"]) == ist(2026, 3, 3, 6, 30)
    assert s["tomorrow_start_at"] is None
    assert api.at(ist(2026, 3, 3, 6, 30)).state()["day"]["status"] == "ACTIVE"


def test_cancelling_tomorrow(api):
    schedule(api, TOMORROW, "07:00")
    assert cancel(api, TOMORROW).json()["tomorrow_start_at"] is None
    assert cancel(api, TOMORROW).status_code == 200        # nothing left to cancel: still fine
    assert api.at(ist(2026, 3, 3, 9, 0)).state()["day"]["status"] == "PENDING"


def test_after_midnight_belongs_to_the_same_study_day(api):
    r = schedule(api, TODAY, "01:30").json()               # 01:30 on the 3rd, before the reset
    assert parse(r["day"]["scheduled_start_at"]) == ist(2026, 3, 3, 1, 30)


def test_rejected_times_and_days(api):
    api.at(ist(2026, 3, 2, 9, 0))
    cases = [
        (TODAY, "08:00", 400, "time_passed"),
        (TODAY, "09:00", 400, "time_passed"),
        (TOMORROW, "05:10", 400, "too_early"),            # inside the 15-min late grace
        ("2026-03-04", "07:00", 400, "invalid_study_date"),
        ("2026-03-01", "23:00", 400, "invalid_study_date"),
    ]
    for study_date, at, status, code in cases:
        r = schedule(api, study_date, at)
        assert (r.status_code, r.json()["error"]["code"]) == (status, code), (study_date, at)
    assert schedule(api, TODAY, "7 PM").status_code == 422


def test_not_while_yesterday_is_finalizing(api):
    api.state()                                            # opens 2 March
    api.at(ist(2026, 3, 3, 5, 5))
    r = schedule(api, TOMORROW, "08:00")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "day_finalizing")


def test_only_the_dashboard_can_schedule(api):
    assert schedule(api, TODAY, "10:00", headers=api.android).status_code == 403
    assert schedule(api, TODAY, "10:00", headers=api.mac).status_code == 403
    assert cancel(api, TODAY, headers=api.android).status_code == 403
    assert api.client.put(f"/api/v1/days/{TODAY}/scheduled-start",
                          json={"time": "10:00"}).status_code == 401
