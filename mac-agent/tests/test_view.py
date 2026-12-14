from focuslock_agent.agent import Snapshot
from focuslock_agent.api import Status
from focuslock_agent.rules import Verdict
from focuslock_agent.view import bar, build_view, hm
from tests.helpers import at, status_json


def snap(**kw):
    base = dict(paired=True, device_name="Mac", server_url="http://b",
                status=Status.parse(status_json(verified=90, required=480, debt_req=60,
                                                debt_done=60)),
                online=True, revoked=False, paused=False, tracking=True,
                verdict=Verdict.GOOD, reason="Code is allowed", face=True, camera_error=None,
                held_back=0, outbox=0, rules=3, last_sync=at(0))
    base.update(kw)
    return Snapshot(**base)


def test_helpers():
    assert hm(425) == "7:05"
    assert bar(0, 0) == "▰" * 10
    assert bar(30, 60) == "▰" * 5 + "▱" * 5
    assert bar(90, 60) == "▰" * 10


def test_two_progress_bars_and_counting_title():
    v = build_view(snap())
    assert v.title == "● 🔒 1:30/8:00"
    assert v.lines[0] == "Studying — phone locked"
    assert v.lines[1].startswith("Debt") and v.lines[1].endswith("1:00 / 1:00")
    assert v.lines[2].startswith("Target") and v.lines[2].endswith("0:30 / 7:00")
    assert v.lines[3] == "Now: ✓ counting — Code is allowed, face ✓"


def test_no_debt_bar_without_debt():
    v = build_view(snap(status=Status.parse(status_json(verified=10))))
    assert not any(line.startswith("Debt") for line in v.lines)


def test_not_counting_reasons():
    assert "Now: ✗ youtube.com is blocked" in build_view(
        snap(verdict=Verdict.BLOCKED, reason="youtube.com is blocked")).lines
    v = build_view(snap(face=False))
    assert v.title.startswith("🔒")
    assert "Now: ✗ — Code is allowed, no face" in v.lines


def test_unpaired_offline_paused():
    assert build_view(snap(paired=False, status=None)).title == "FocusLock ⚠︎"
    v = build_view(snap(online=False, outbox=4))
    assert v.title.endswith("⚠︎")
    assert v.lines[-1] == "Offline — retrying every minute · 4 min queued"
    assert build_view(snap(paused=True, tracking=False, reason="Paused")).title.endswith("⏸")
