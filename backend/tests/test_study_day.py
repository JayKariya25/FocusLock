"""Day lifecycle: Start Day, no auto-start, debt carry-over, cap, never unlocking between days."""

from tests.helpers import ist, parse


def _meet_target_on_march_2(api):
    api.at(ist(2026, 3, 2, 7, 0)).start()
    api.at(ist(2026, 3, 2, 14, 0)).study(ist(2026, 3, 2, 7, 0), 420)


def test_first_request_opens_pending_unlocked_day(api):
    s = api.state()
    assert s["day"]["study_date"] == "2026-03-02"
    assert s["day"]["status"] == "PENDING"
    assert s["lock"] == {"locked": False, "reason": "NOT_STARTED", "unlocked_until": None}
    assert s["progress"]["required_minutes"] == 420
    assert parse(s["day"]["starts_at"]) == ist(2026, 3, 2, 5, 0)
    assert parse(s["day"]["ends_at"]) == ist(2026, 3, 3, 5, 0)
    assert s["day"]["scheduled_start_at"] is None
    assert s["tomorrow_start_at"] is None


def test_start_day_locks_and_only_counts_minutes_after_start(api):
    r = api.at(ist(2026, 3, 2, 7, 0)).start()
    assert r.status_code == 200
    assert r.json()["day"]["start_source"] == "MANUAL"
    assert r.json()["lock"]["reason"] == "STUDY_REQUIRED"

    hb = api.at(ist(2026, 3, 2, 7, 30)).study(ist(2026, 3, 2, 6, 30), 60).json()
    assert hb["accepted"] == 30       # 07:00–07:29
    assert hb["not_counted"] == 30    # 06:30–06:59, before Start Day
    assert hb["status"]["progress"]["verified_minutes"] == 30


def test_start_day_twice_is_rejected(api):
    api.at(ist(2026, 3, 2, 7, 0)).start()
    r = api.start()
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "day_already_started"


def test_a_day_nobody_starts_never_locks_but_ends_as_full_debt(api):
    for hour in (8, 12, 23):
        s = api.at(ist(2026, 3, 2, hour, 0)).state()
        assert (s["day"]["status"], s["lock"]["locked"]) == ("PENDING", False)
    hb = api.study(ist(2026, 3, 2, 22, 0), 30).json()
    assert (hb["accepted"], hb["not_counted"]) == (0, 30)

    s = api.at(ist(2026, 3, 3, 5, 16)).state()
    assert s["lock"]["reason"] == "CARRIED_DEBT"            # tomorrow starts locked
    day = api.day("2026-03-02")
    assert (day["status"], day["start_source"], day["debt_out_minutes"]) == ("MISSED", None, 420)


def test_meeting_target_unlocks_and_logs_event(api):
    _meet_target_on_march_2(api)
    s = api.state()
    assert s["day"]["status"] == "MET"
    assert s["lock"] == {"locked": False, "reason": "TARGET_MET", "unlocked_until": None}
    events = api.client.get("/api/v1/unlock-events", headers=api.user).json()
    assert [e["type"] for e in events] == ["TARGET_MET"]


def test_overflow_gives_no_credit_but_is_recorded(api):
    api.at(ist(2026, 3, 2, 7, 0)).start()
    api.at(ist(2026, 3, 2, 16, 0)).study(ist(2026, 3, 2, 7, 0), 540)
    s = api.at(ist(2026, 3, 3, 6, 0)).state()
    assert s["progress"]["carried_debt_minutes"] == 0
    assert s["progress"]["required_minutes"] == 420
    yesterday = api.day("2026-03-02")
    assert (yesterday["verified_minutes"], yesterday["debt_out_minutes"]) == (540, 0)


def test_missed_day_carries_debt_and_phone_never_unlocks_between_days(api):
    api.at(ist(2026, 3, 2, 7, 0)).start()
    api.at(ist(2026, 3, 2, 12, 0)).study(ist(2026, 3, 2, 7, 0), 300)  # 120 short

    for when in (ist(2026, 3, 2, 23, 0), ist(2026, 3, 3, 4, 59)):
        assert api.at(when).state()["lock"]["locked"] is True

    # 05:05 — previous day is finalizing (late-heartbeat grace) and still locks the phone
    s = api.at(ist(2026, 3, 3, 5, 5)).state()
    assert (s["day"]["study_date"], s["finalizing"]) == ("2026-03-02", True)
    assert s["lock"]["reason"] == "STUDY_REQUIRED"

    # 05:16 — new day opened in carried-debt state: locked, counter not running
    s = api.at(ist(2026, 3, 3, 5, 16)).state()
    assert s["day"]["study_date"] == "2026-03-03"
    assert s["day"]["status"] == "PENDING"
    assert s["lock"]["reason"] == "CARRIED_DEBT"
    assert s["progress"]["debt"] == {"required_minutes": 120, "done_minutes": 0}
    assert s["progress"]["target"] == {"required_minutes": 420, "done_minutes": 0}
    assert s["progress"]["required_minutes"] == 540
    assert api.at(ist(2026, 3, 3, 7, 0)).state()["lock"]["locked"] is True

    assert api.day("2026-03-02")["status"] == "MISSED"
    assert api.day("2026-03-02")["debt_out_minutes"] == 120

    # Start Day 07:30; minutes pay the debt first, then today's target
    assert api.at(ist(2026, 3, 3, 7, 30)).start().status_code == 200
    s = api.at(ist(2026, 3, 3, 10, 0)).study(ist(2026, 3, 3, 7, 30), 150).json()["status"]
    assert s["progress"]["debt"] == {"required_minutes": 120, "done_minutes": 120}
    assert s["progress"]["target"] == {"required_minutes": 420, "done_minutes": 30}
    assert s["lock"]["locked"] is True

    s = api.at(ist(2026, 3, 3, 16, 30)).study(ist(2026, 3, 3, 10, 0), 390).json()["status"]
    assert s["progress"]["verified_minutes"] == 540
    assert s["lock"]["reason"] == "TARGET_MET"


def test_debt_cap_writes_off_excess_debt(api):
    api.at(ist(2026, 3, 2, 7, 0)).start()          # then study nothing → 420 debt
    s = api.at(ist(2026, 3, 3, 5, 16)).state()
    p = s["progress"]
    assert p["carried_debt_minutes"] == 420
    assert p["required_minutes"] == 600              # min(420 + 420, 600)
    assert p["debt"]["required_minutes"] == 180
    assert p["target"]["required_minutes"] == 420
    assert p["written_off_minutes"] == 240


def test_backend_asleep_for_days_catches_up_with_capped_debt(api):
    api.state()                                       # opens 2026-03-02
    s = api.at(ist(2026, 3, 5, 6, 0)).state()
    assert s["day"]["study_date"] == "2026-03-05"
    assert s["lock"]["reason"] == "CARRIED_DEBT"
    assert s["progress"]["carried_debt_minutes"] == 600

    by_date = {d["study_date"]: d for d in api.days()}
    for d in ("2026-03-02", "2026-03-03", "2026-03-04"):
        assert by_date[d]["status"] == "MISSED"
        assert by_date[d]["start_source"] is None            # nobody started them
    assert by_date["2026-03-02"]["debt_out_minutes"] == 420
    assert by_date["2026-03-03"]["written_off_minutes"] == 240
    assert by_date["2026-03-04"]["required_minutes"] == 600   # never above the cap
    assert by_date["2026-03-04"]["written_off_minutes"] == 420


def test_after_met_day_morning_is_free_until_start_day(api):
    _meet_target_on_march_2(api)
    for hour in (6, 8, 11):
        assert api.at(ist(2026, 3, 3, hour, 0)).state()["lock"]["reason"] == "NOT_STARTED"
    assert api.start().json()["lock"]["reason"] == "STUDY_REQUIRED"


def test_cannot_start_new_day_while_previous_is_finalizing(api):
    _meet_target_on_march_2(api)
    r = api.at(ist(2026, 3, 3, 5, 5)).start()
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "day_finalizing"
    assert api.at(ist(2026, 3, 3, 5, 15)).start().status_code == 200


def test_tasks_belong_to_current_day(api):
    r = api.client.post("/api/v1/days/current/tasks", json={"title": "DP problems"},
                        headers=api.user)
    assert r.status_code == 201
    task_id = r.json()["id"]
    r = api.client.patch(f"/api/v1/tasks/{task_id}", json={"done": True}, headers=api.user)
    assert r.json()["done"] is True
    assert len(api.client.get("/api/v1/days/current/tasks", headers=api.user).json()) == 1
    # tomorrow starts with an empty list
    api.at(ist(2026, 3, 3, 6, 0))
    assert api.client.get("/api/v1/days/current/tasks", headers=api.user).json() == []
