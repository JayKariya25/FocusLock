"""Menu bar text, built from an agent Snapshot. Pure function — no AppKit."""

from dataclasses import dataclass

from focuslock_agent.agent import Snapshot
from focuslock_agent.rules import Verdict

REASONS = {
    "STUDY_REQUIRED": "Studying — phone locked",
    "CARRIED_DEBT": "Carried debt — phone locked, press Start Day",
    "NOT_STARTED": "Day not started — phone unlocked",
    "TARGET_MET": "Target met — phone unlocked",
    "EMERGENCY_UNLOCK": "Emergency unlock active",
}


@dataclass(frozen=True)
class MenuView:
    title: str
    lines: list[str]


def hm(minutes: int) -> str:
    return f"{minutes // 60}:{minutes % 60:02d}"


def bar(done: int, required: int, width: int = 10) -> str:
    filled = width if required <= 0 else min(width, round(width * done / required))
    return "▰" * filled + "▱" * (width - filled)


def build_view(s: Snapshot) -> MenuView:
    lines: list[str] = []
    counting = s.tracking and s.verdict is Verdict.GOOD and bool(s.face)

    if not s.paired or s.revoked:
        title = "FocusLock ⚠︎"
    elif s.status is None:
        title = "FocusLock …"
    else:
        st = s.status
        icon = "🔒" if st.locked else "🔓"
        title = f"{icon} {hm(st.verified)}/{hm(st.required)}"
        if counting:
            title = "● " + title
    if s.paused:
        title += " ⏸"
    elif s.paired and not s.revoked and not s.online and s.status is not None:
        title += " ⚠︎"

    if s.status is not None:
        st = s.status
        lines.append(REASONS.get(st.reason, st.reason))
        if st.debt.required > 0:
            lines.append(f"Debt     {bar(st.debt.done, st.debt.required)}  "
                         f"{hm(st.debt.done)} / {hm(st.debt.required)}")
        lines.append(f"Target  {bar(st.target.done, st.target.required)}  "
                     f"{hm(st.target.done)} / {hm(st.target.required)}")

    if not s.tracking:
        lines.append(f"Now: {s.reason}")
    elif s.verdict is Verdict.GOOD:
        face = "face ✓" if s.face else "no face"
        lines.append(f"Now: {'✓ counting' if counting else '✗'} — {s.reason}, {face}")
    else:
        lines.append(f"Now: ✗ {s.reason}")
    if s.held_back:
        lines.append(f"Holding {s.held_back} min (face grace period)")
    if s.camera_error and s.tracking and s.verdict is Verdict.GOOD:
        lines.append(f"Camera: {s.camera_error}")

    if s.revoked:
        lines.append("Device revoked — pair this Mac again")
    elif s.paired:
        queued = f" · {s.outbox} min queued" if s.outbox else ""
        if s.online and s.last_sync:
            lines.append(f"Synced {s.last_sync.astimezone():%H:%M}{queued}")
        else:
            lines.append(f"Offline — retrying every minute{queued}")
    return MenuView(title, lines)
