"""Local paths and the persisted (non-secret) agent config. The device token lives in the
Keychain (see credentials.py), never in these files."""

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

APP_SUPPORT = Path(
    os.environ.get("FOCUSLOCK_HOME", Path.home() / "Library/Application Support/FocusLock")
)
LOG_DIR = Path(os.environ.get("FOCUSLOCK_LOG_DIR", Path.home() / "Library/Logs/FocusLock"))
CONFIG_FILE = APP_SUPPORT / "agent.json"
CACHE_FILE = APP_SUPPORT / "remote-config.json"  # last settings + rules, for offline restarts
OUTBOX_DB = APP_SUPPORT / "outbox.sqlite3"

FACE_MODEL = Path(__file__).parent / "models" / "blaze_face_short_range.tflite"
FACE_MODEL_SHA256 = "b4578f35940bf5a1a655214a1cce5cab13eba73c1297cd78e1a04c2380b0152f"

DEFAULT_SERVER = "http://localhost:8000"


@dataclass
class AgentConfig:
    server_url: str = DEFAULT_SERVER
    device_id: int | None = None
    device_name: str | None = None

    @property
    def paired(self) -> bool:
        return self.device_id is not None

    @classmethod
    def load(cls, path: Path = CONFIG_FILE) -> "AgentConfig":
        try:
            data = json.loads(path.read_text())
        except FileNotFoundError:
            return cls()
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    def save(self, path: Path = CONFIG_FILE) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2))
        tmp.replace(path)


def load_cache(path: Path = CACHE_FILE) -> dict:
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_cache(data: dict, path: Path = CACHE_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)
