"""Guard rail for the README promise: frames are never stored, encoded, or sent."""

import re
from pathlib import Path

import focuslock_agent

PKG = Path(focuslock_agent.__file__).parent
FORBIDDEN = re.compile(r"\b(imwrite|imencode|VideoWriter|tofile|np\.savez?|PIL|base64|pickle)\b")


def test_no_image_persistence_or_encoding_anywhere():
    offenders = [
        f"{path.name}:{n}: {line.strip()}"
        for path in PKG.rglob("*.py")
        for n, line in enumerate(path.read_text().splitlines(), 1)
        if FORBIDDEN.search(line) and not line.lstrip().startswith("#")
    ]
    assert offenders == []


def test_camera_frames_only_touched_in_face_module():
    users = sorted(p.name for p in PKG.rglob("*.py")
                   if re.search(r"\bcv2\b", p.read_text()))
    assert users == ["face.py"]


def test_heartbeat_payload_has_no_image_fields():
    from focuslock_agent.verifier import Minute, MinuteState
    from tests.helpers import at

    payload = Minute(at(0), MinuteState.VERIFIED, 100, (at(0),), "a.b", "A", None).payload()
    assert set(payload) == {"minute_ts", "face_ratio", "app_bundle_id", "app_name", "domain"}
