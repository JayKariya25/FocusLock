from datetime import UTC, datetime, timedelta

from focuslock_agent.rules import Verdict
from focuslock_agent.verifier import MinuteVerifier, Sample

T0 = datetime(2026, 12, 12, 4, 0, tzinfo=UTC)  # 09:30 IST
VSCODE = ("com.microsoft.VSCode", "Code", None)

ALL = [True] * 8
NONE = [False] * 8
HALF = [True, False] * 4  # 50% — below the 70% presence ratio


def at(minute: int, second: float = 0) -> datetime:
    return T0 + timedelta(minutes=minute, seconds=second)


def feed(v: MinuteVerifier, minute: int, faces: list[bool], verdicts=None, app=VSCODE,
         step: int = 8) -> list[int]:
    """Feed one minute of samples (every `step` s); return indexes of minutes released."""
    out = []
    for i, face in enumerate(faces):
        verdict = verdicts[i] if verdicts else Verdict.GOOD
        out += v.add(Sample(at(minute, step * i), verdict, face, *app))
    return [idx(m.minute_ts) for m in out]


def close(v: MinuteVerifier, minute: int) -> list[int]:
    """Tick at the end of `minute` so it gets classified."""
    return [idx(m.minute_ts) for m in v.tick(at(minute + 1))]


def idx(ts: datetime) -> int:
    return int((ts - T0).total_seconds() // 60)


def status_json(*, status="ACTIVE", locked=True, reason="STUDY_REQUIRED", verified=0,
                required=420, debt_req=0, debt_done=0, config_version=1,
                auto_start="2026-12-12T02:30:00+00:00") -> dict:
    return {
        "server_time": T0.isoformat(),
        "config_version": config_version,
        "finalizing": False,
        "day": {
            "study_date": "2026-12-12", "status": status,
            "starts_at": "2026-12-11T23:30:00+00:00", "ends_at": "2026-12-12T23:30:00+00:00",
            "auto_start_at": auto_start, "started_at": None, "start_source": None,
            "met_at": None, "closed_at": None,
        },
        "progress": {
            "verified_minutes": verified, "required_minutes": required,
            "remaining_minutes": max(0, required - verified), "carried_debt_minutes": debt_req,
            "written_off_minutes": 0,
            "debt": {"required_minutes": debt_req, "done_minutes": debt_done},
            "target": {"required_minutes": required - debt_req,
                       "done_minutes": max(0, verified - debt_req)},
        },
        "lock": {"locked": locked, "reason": reason, "unlocked_until": None},
    }
