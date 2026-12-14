from datetime import timedelta

from focuslock_agent.outbox import Outbox
from focuslock_agent.verifier import Minute, MinuteState
from tests.helpers import at


def minute(i: int) -> Minute:
    return Minute(at(i), MinuteState.VERIFIED, 100, (), "com.microsoft.VSCode", "Code", None)


def test_put_peek_remove(tmp_path):
    box = Outbox(tmp_path / "o.sqlite3")
    box.put([minute(1), minute(0)])
    batch = box.peek()
    assert [m["minute_ts"] for m in batch] == [at(0).isoformat(), at(1).isoformat()]
    box.remove([batch[0]["minute_ts"]])
    assert box.count() == 1


def test_duplicates_are_ignored(tmp_path):
    box = Outbox(tmp_path / "o.sqlite3")
    box.put([minute(0)])
    box.put([minute(0)])
    assert box.count() == 1


def test_survives_restart(tmp_path):
    path = tmp_path / "o.sqlite3"
    box = Outbox(path)
    box.put([minute(0)])
    box.close()
    assert Outbox(path).count() == 1


def test_prune_drops_minutes_older_than_two_days(tmp_path):
    box = Outbox(tmp_path / "o.sqlite3")
    box.put([minute(0), minute(10)])
    assert box.prune(at(10) + timedelta(days=2)) == 1
    assert box.count() == 1


def test_peek_limit(tmp_path):
    box = Outbox(tmp_path / "o.sqlite3")
    box.put([minute(i) for i in range(5)])
    assert len(box.peek(limit=3)) == 3
