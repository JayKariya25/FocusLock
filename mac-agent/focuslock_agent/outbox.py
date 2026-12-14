"""SQLite queue of verified minutes that haven't reached the backend yet.

Survives restarts and offline periods; the backend dedupes by minute, so replaying is safe.
Rows contain only what POST /heartbeat sends (timestamp, face %, app, domain) — no images.
"""

import json
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path

from focuslock_agent.verifier import Minute

KEEP_FOR = timedelta(days=2)  # older minutes can't count anymore (their day has closed)


class Outbox:
    def __init__(self, path: Path | str) -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS minutes (minute_ts TEXT PRIMARY KEY, payload TEXT NOT NULL)"
        )

    def put(self, minutes: list[Minute]) -> None:
        if not minutes:
            return
        with self._lock:
            self._db.executemany(
                "INSERT OR IGNORE INTO minutes VALUES (?, ?)",
                [(m.minute_ts.isoformat(), json.dumps(m.payload())) for m in minutes],
            )

    def peek(self, limit: int = 1440) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT payload FROM minutes ORDER BY minute_ts LIMIT ?", (limit,)
            ).fetchall()
        return [json.loads(r[0]) for r in rows]

    def remove(self, minute_ts: list[str]) -> None:
        with self._lock:
            self._db.executemany("DELETE FROM minutes WHERE minute_ts = ?",
                                 [(ts,) for ts in minute_ts])

    def prune(self, now: datetime) -> int:
        with self._lock:
            cur = self._db.execute("DELETE FROM minutes WHERE minute_ts < ?",
                                   ((now - KEEP_FOR).isoformat(),))
        return cur.rowcount

    def count(self) -> int:
        with self._lock:
            return self._db.execute("SELECT count(*) FROM minutes").fetchone()[0]

    def close(self) -> None:
        with self._lock:
            self._db.close()
