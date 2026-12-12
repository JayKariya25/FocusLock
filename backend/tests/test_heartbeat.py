"""Heartbeat ingest: dedupe, validation, and the late-heartbeat grace window."""

from tests.helpers import iso, ist


def test_same_minute_is_never_counted_twice(api):
    api.at(ist(2026, 3, 2, 7, 0)).start()
    first = api.at(ist(2026, 3, 2, 8, 0)).study(ist(2026, 3, 2, 7, 0), 30).json()
    retry = api.study(ist(2026, 3, 2, 7, 0), 30).json()
    assert first["accepted"] == 30
    assert (retry["accepted"], retry["duplicates"]) == (0, 30)
    assert retry["status"]["progress"]["verified_minutes"] == 30


def test_duplicates_within_batch_and_sub_minute_timestamps(api):
    api.at(ist(2026, 3, 2, 7, 0)).start()
    api.at(ist(2026, 3, 2, 8, 0))
    ts = [ist(2026, 3, 2, 7, 45, 30), ist(2026, 3, 2, 7, 45, 0), ist(2026, 3, 2, 7, 46)]
    body = {"minutes": [{"minute_ts": iso(t), "face_ratio": 80} for t in ts]}
    r = api.client.post("/api/v1/heartbeat", json=body, headers=api.mac).json()
    assert (r["accepted"], r["duplicates"]) == (2, 1)   # 07:45:30 floors to 07:45


def test_two_macs_cannot_double_count(api, pair):
    second_mac = pair("MAC_AGENT", "iMac")
    api.at(ist(2026, 3, 2, 7, 0)).start()
    api.at(ist(2026, 3, 2, 8, 0)).study(ist(2026, 3, 2, 7, 0), 30)
    r = api.study(ist(2026, 3, 2, 7, 0), 40, headers=second_mac).json()
    assert (r["accepted"], r["duplicates"]) == (10, 30)
    assert r["status"]["progress"]["verified_minutes"] == 40


def test_future_minutes_are_rejected(api):
    api.at(ist(2026, 3, 2, 7, 0)).start()
    r = api.at(ist(2026, 3, 2, 8, 0)).study(ist(2026, 3, 2, 8, 5), 3).json()
    assert (r["accepted"], r["rejected"]) == (0, 3)


def test_naive_timestamps_are_refused(api):
    api.at(ist(2026, 3, 2, 7, 0)).start()
    body = {"minutes": [{"minute_ts": "2026-03-02T07:30:00", "face_ratio": 80}]}
    assert api.client.post("/api/v1/heartbeat", json=body, headers=api.mac).status_code == 422


def test_only_the_mac_agent_can_send_heartbeats(api):
    assert api.study(ist(2026, 3, 2, 5, 0), 1, headers=api.android).status_code == 403
    assert api.study(ist(2026, 3, 2, 5, 0), 1, headers=api.user).status_code == 403


# --- late-heartbeat grace --------------------------------------------------------

def _study_410_of_420(api):
    api.at(ist(2026, 3, 2, 7, 0)).start()
    api.at(ist(2026, 3, 2, 23, 0)).study(ist(2026, 3, 2, 7, 0), 410)


def test_offline_minutes_near_reset_count_within_grace(api):
    _study_410_of_420(api)
    # Agent was offline 04:50–05:10 and flushes its buffer at 05:10
    r = api.at(ist(2026, 3, 3, 5, 10)).study(ist(2026, 3, 3, 4, 50), 10).json()
    assert r["accepted"] == 10
    assert r["status"]["day"]["study_date"] == "2026-03-02"
    assert r["status"]["lock"]["reason"] == "TARGET_MET"

    s = api.at(ist(2026, 3, 3, 5, 16)).state()
    assert s["progress"]["carried_debt_minutes"] == 0
    assert s["lock"]["reason"] == "NOT_STARTED"
    assert api.day("2026-03-02")["status"] == "MET"


def test_minutes_arriving_after_grace_are_rejected(api):
    _study_410_of_420(api)
    r = api.at(ist(2026, 3, 3, 5, 16)).study(ist(2026, 3, 3, 4, 50), 10).json()
    assert (r["accepted"], r["rejected"]) == (0, 10)
    assert api.day("2026-03-02")["status"] == "MISSED"
    assert r["status"]["progress"]["debt"]["required_minutes"] == 10
    assert r["status"]["lock"]["reason"] == "CARRIED_DEBT"


def test_day_closes_only_after_grace_window(api):
    api.at(ist(2026, 3, 2, 7, 0)).start()
    s = api.at(ist(2026, 3, 3, 5, 14, 59)).state()
    assert (s["day"]["study_date"], s["finalizing"]) == ("2026-03-02", True)
    assert api.day("2026-03-02")["closed_at"] is None

    # New-day minutes arriving during the grace window don't count (day not started)
    r = api.study(ist(2026, 3, 3, 5, 0), 5).json()
    assert r["not_counted"] == 5

    s = api.at(ist(2026, 3, 3, 5, 15)).state()
    assert (s["day"]["study_date"], s["finalizing"]) == ("2026-03-03", False)
    assert api.day("2026-03-02")["closed_at"] is not None


def test_grace_window_is_configurable(api):
    r = api.patch_settings(late_heartbeat_grace_minutes=5)  # shorter = stricter → immediate
    assert r.json()["applied_now"] == ["late_heartbeat_grace_minutes"]
    assert api.at(ist(2026, 3, 3, 5, 4)).state()["day"]["study_date"] == "2026-03-02"
    assert api.at(ist(2026, 3, 3, 5, 5)).state()["day"]["study_date"] == "2026-03-03"
