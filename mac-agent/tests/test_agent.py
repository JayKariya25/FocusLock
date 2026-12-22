from datetime import timedelta

import httpx
import pytest

from focuslock_agent.agent import Agent
from focuslock_agent.config import AgentConfig
from focuslock_agent.outbox import Outbox
from focuslock_agent.rules import Activity, Verdict
from tests.fake_backend import FakeBackend
from tests.helpers import at, status_json

VSCODE = Activity("com.microsoft.VSCode", "Code")
SLACK = Activity("com.tinyspeck.slackmacgap", "Slack")


class FakeActivity:
    def __init__(self, act=VSCODE):
        self.act = act

    def sample(self):
        return self.act


class FakeFaces:
    def __init__(self, present=True):
        self.present = present
        self.samples = 0
        self.released = 0
        self.error = None

    def sample(self, now):
        self.samples += 1
        return self.present

    def idle(self, now, force=False):
        if force:
            self.released += 1

    def close(self):
        pass


@pytest.fixture
def backend():
    return FakeBackend()


def make_agent(backend, *, paired=True, activity=None, faces=None):
    cfg = AgentConfig("http://backend", 7 if paired else None, "Test Mac" if paired else None)
    return Agent(cfg, Outbox(":memory:"), activity or FakeActivity(), faces or FakeFaces(),
                 token="device-jwt" if paired else None,
                 api_factory=backend.client_factory(), persist=False)


def study(agent, minutes: int, start: int = 0):
    for m in range(start, start + minutes):
        for s in range(0, 60, 8):
            agent.sample_once(at(m, s))
    agent.sample_once(at(start + minutes, 0))  # closes the last minute


def test_first_sync_downloads_rules_and_settings(backend):
    backend.settings["face_sample_seconds"] = 10
    agent = make_agent(backend)
    agent.sync_once(at(0))
    assert backend.calls == ["GET /state", "GET /settings", "GET /rules"]
    assert agent.verifier.config.sample_seconds == 10
    assert agent.rules.allow_apps == {"com.microsoft.vscode"}
    agent.sync_once(at(1))
    assert backend.calls[-1] == "GET /state"  # same config_version → no refetch


def test_config_version_bump_refetches(backend):
    agent = make_agent(backend)
    agent.sync_once(at(0))
    backend.status = status_json(config_version=2)
    backend.rules = []
    agent.sync_once(at(1))
    assert backend.calls[-2:] == ["GET /settings", "GET /rules"]
    assert len(agent.rules) == 0


def test_verified_minutes_are_queued_then_sent(backend):
    agent = make_agent(backend)
    agent.sync_once(at(0))
    study(agent, 3)
    assert agent.outbox.count() == 3
    agent.sync_once(at(3, 5))
    assert [m["minute_ts"] for m in backend.received] == [at(i).isoformat() for i in range(3)]
    assert backend.received[0]["app_bundle_id"] == "com.microsoft.VSCode"
    assert backend.received[0]["face_ratio"] == 100
    assert agent.outbox.count() == 0


def test_no_tracking_before_start_day(backend):
    backend.status = status_json(status="PENDING", locked=False, reason="NOT_STARTED")
    faces = FakeFaces()
    agent = make_agent(backend, faces=faces)
    agent.sync_once(at(0))
    study(agent, 2)
    assert faces.samples == 0  # camera never used
    assert agent.outbox.count() == 0
    assert agent.snapshot().reason.startswith("Day not started")


def test_never_tracks_a_day_nobody_started(backend):
    backend.status = status_json(status="PENDING", locked=True, reason="CARRIED_DEBT")
    agent = make_agent(backend)
    agent.sync_once(at(0))
    assert agent.should_track(at(4))[0] is False  # (a status over 5 min old means offline)


def test_tracks_once_the_scheduled_start_is_due(backend):
    backend.status = status_json(status="PENDING", locked=True, reason="CARRIED_DEBT",
                                 scheduled_start=at(1).isoformat())
    agent = make_agent(backend)
    agent.sync_once(at(0))
    assert agent.should_track(at(0, 30))[0] is False
    assert agent.should_track(at(1))[0] is True


def test_minutes_after_target_met_are_still_recorded(backend):
    backend.status = status_json(status="MET", locked=False, reason="TARGET_MET",
                                 verified=420)
    agent = make_agent(backend)
    agent.sync_once(at(0))
    study(agent, 1)
    assert agent.outbox.count() == 1


def test_camera_only_used_for_allowed_activity(backend):
    faces = FakeFaces()
    act = FakeActivity(SLACK)
    agent = make_agent(backend, activity=act, faces=faces)
    agent.sync_once(at(0))
    study(agent, 1)
    assert faces.samples == 0
    assert agent.outbox.count() == 0
    assert agent.snapshot().verdict is Verdict.NEUTRAL
    act.act = VSCODE
    agent.sample_once(at(1, 10))
    assert faces.samples == 1


def test_offline_keeps_recording_and_queues(backend):
    agent = make_agent(backend)
    agent.sync_once(at(0))
    backend.fail_with = httpx.ConnectError("offline")
    study(agent, 2)
    agent.sync_once(at(2, 5))
    snap = agent.snapshot()
    assert not snap.online
    assert agent.outbox.count() == 2
    # Long outage: status is stale, but the agent keeps recording.
    assert agent.should_track(at(0) + timedelta(hours=2))[0] is True
    backend.fail_with = None
    agent.sync_once(at(3))
    assert agent.outbox.count() == 0 and len(backend.received) == 2


def test_revoked_device_stops_tracking(backend):
    agent = make_agent(backend)
    backend.fail_with = 401
    agent.sync_once(at(0))
    assert agent.snapshot().revoked
    track, why = agent.should_track(at(0))
    assert not track and "unpaired" in why


def test_unacceptable_batch_is_dropped(backend):
    agent = make_agent(backend)
    agent.sync_once(at(0))
    study(agent, 1)
    backend.fail_with = 422
    agent.sync_once(at(1, 5))
    assert agent.outbox.count() == 0


def test_pause_stops_sampling(backend):
    faces = FakeFaces()
    agent = make_agent(backend, faces=faces)
    agent.sync_once(at(0))
    agent.set_paused(True)
    study(agent, 2)
    assert faces.samples == 0 and agent.outbox.count() == 0
    assert agent.snapshot().reason == "Paused"


def test_unpaired_agent_does_nothing(backend):
    agent = make_agent(backend, paired=False)
    agent.sync_once(at(0))
    study(agent, 1)
    assert backend.calls == [] and agent.outbox.count() == 0


def test_pair_claims_code_and_starts_syncing(backend):
    agent = make_agent(backend, paired=False)
    result = agent.pair("http://backend/", "ABCD-EFGH", "Jay's MacBook")
    assert result["device"]["id"] == 7
    assert agent.cfg.paired and agent.cfg.server_url == "http://backend"
    agent.sync_once(at(0))
    assert "GET /state" in backend.calls


def test_no_face_means_no_minutes(backend):
    agent = make_agent(backend, faces=FakeFaces(present=False))
    agent.sync_once(at(0))
    study(agent, 3)
    assert agent.outbox.count() == 0
