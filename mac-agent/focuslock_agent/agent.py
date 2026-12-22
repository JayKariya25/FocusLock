"""Agent core: a sampling loop (every face_sample_seconds) and a sync loop (every 60 s).

Platform-independent: the activity and face samplers are injected, so tests drive
`sample_once()` / `sync_once()` with fakes and a fixed clock.
"""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Protocol

from focuslock_agent import config as cfgmod
from focuslock_agent import credentials
from focuslock_agent.api import ApiClient, ApiError, Status, Unauthorized, Unavailable
from focuslock_agent.config import AgentConfig
from focuslock_agent.outbox import Outbox
from focuslock_agent.rules import Activity, RuleSet, Verdict
from focuslock_agent.verifier import MinuteVerifier, Sample, VerifierConfig

log = logging.getLogger(__name__)

SYNC_INTERVAL = 60
STATUS_STALE = timedelta(minutes=5)  # older than this → assume offline, keep recording


class ActivitySource(Protocol):
    def sample(self) -> Activity: ...


class FaceSource(Protocol):
    error: str | None

    def sample(self, now: datetime) -> bool | None: ...
    def idle(self, now: datetime, force: bool = False) -> None: ...
    def close(self) -> None: ...


@dataclass(frozen=True)
class Snapshot:
    """Everything the menu bar shows, copied under the lock."""

    paired: bool
    device_name: str | None
    server_url: str
    status: Status | None
    online: bool
    revoked: bool
    paused: bool
    tracking: bool
    verdict: Verdict | None
    reason: str
    face: bool | None
    camera_error: str | None
    held_back: int
    outbox: int
    rules: int
    last_sync: datetime | None


def utcnow() -> datetime:
    return datetime.now(UTC)


class Agent:
    def __init__(
        self,
        cfg: AgentConfig,
        outbox: Outbox,
        activity: ActivitySource,
        faces: FaceSource,
        *,
        token: str | None = None,
        api_factory: Callable[..., ApiClient] = ApiClient,
        clock: Callable[[], datetime] = utcnow,
        cache_path=None,
        persist: bool = True,
    ) -> None:
        self.cfg = cfg
        self.outbox = outbox
        self.activity = activity
        self.faces = faces
        self.clock = clock
        self._api_factory = api_factory
        self._cache_path = cache_path or cfgmod.CACHE_FILE
        self._persist = persist  # False in tests: don't touch Keychain / config files

        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._sync_now = threading.Event()
        self._threads: list[threading.Thread] = []

        self.api = api_factory(cfg.server_url, token) if token else None
        self.verifier = MinuteVerifier()
        self.rules = RuleSet()
        self.config_version: int | None = None
        self.status: Status | None = None
        self.status_at: datetime | None = None
        self.online = False
        self.revoked = False
        self.paused = False
        self.tracking = False
        self.verdict: Verdict | None = None
        self.reason = "Starting…"
        self.face: bool | None = None
        self.last_sync: datetime | None = None
        self._load_cache()

    # --- lifecycle -------------------------------------------------------------

    def start(self) -> None:
        for target, name in ((self._sample_loop, "sampler"), (self._sync_loop, "sync")):
            t = threading.Thread(target=target, name=name, daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self) -> None:
        self._stop.set()
        self._sync_now.set()
        for t in self._threads:
            t.join(timeout=5)
        self.faces.close()

    def _sample_loop(self) -> None:
        while not self._stop.is_set():
            started = self.clock()
            try:
                self.sample_once(started)
            except Exception:
                log.exception("sample failed")
            period = self.verifier.config.sample_seconds
            elapsed = (self.clock() - started).total_seconds()
            self._stop.wait(max(0.5, period - elapsed))

    def _sync_loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.sync_once(self.clock())
            except Exception:
                log.exception("sync failed")
            self._sync_now.wait(SYNC_INTERVAL)
            self._sync_now.clear()

    # --- user actions ----------------------------------------------------------

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            self.paused = paused
        log.info("Tracking %s", "paused" if paused else "resumed")

    def pair(self, server_url: str, code: str, device_name: str) -> dict:
        """Claim a pairing code from the dashboard. Raises ApiError / Unavailable."""
        server_url = server_url.rstrip("/")
        client = self._api_factory(server_url)
        try:
            result = client.claim(code.strip(), device_name)
        finally:
            client.close()
        with self._lock:
            if self._persist:
                credentials.set_token(server_url, result["token"])
            self.cfg = replace(self.cfg, server_url=server_url,
                               device_id=result["device"]["id"], device_name=device_name)
            if self._persist:
                self.cfg.save()
            self.api = self._api_factory(server_url, result["token"])
            self.revoked = False
            self.config_version = None  # force a settings + rules download
        self._sync_now.set()
        return result

    # --- sampling --------------------------------------------------------------

    def should_track(self, now: datetime) -> tuple[bool, str]:
        with self._lock:
            if not self.cfg.paired or self.api is None:
                return False, "Not paired — use “Pair this Mac…”"
            if self.revoked:
                return False, "This Mac was unpaired from the dashboard"
            if self.paused:
                return False, "Paused"
            st, at = self.status, self.status_at
        if st is None or at is None or now - at > STATUS_STALE:
            return True, ""  # offline: keep recording, the backend decides what counts
        if st.day_status in ("ACTIVE", "MET"):
            return True, ""
        start = st.scheduled_start_at
        if st.day_status == "PENDING" and start is not None and now >= start:
            return True, ""  # scheduled start is due; the backend starts the day on next contact
        return False, "Day not started — press Start Day on the dashboard"

    def sample_once(self, now: datetime) -> None:
        track, why = self.should_track(now)
        if not track:
            ready = self.verifier.tick(now)
            self.faces.idle(now, force=True)
            verdict, reason, face = None, why, None
        else:
            act = self.activity.sample()
            result = self.rules.classify(act)
            face = None
            if result.verdict is Verdict.GOOD:
                face = self.faces.sample(now)
            else:
                self.faces.idle(now)
            ready = self.verifier.add(Sample(now, result.verdict, bool(face), act.bundle_id,
                                             act.app_name, act.domain))
            verdict, reason = result.verdict, result.reason
        self.outbox.put(ready)
        if ready:
            log.debug("verified %d minute(s)", len(ready))
        with self._lock:
            self.tracking, self.verdict, self.reason, self.face = track, verdict, reason, face

    # --- sync ------------------------------------------------------------------

    def sync_once(self, now: datetime) -> None:
        with self._lock:
            api = self.api
            if api is None or self.revoked:
                return
        batch = self.outbox.peek(1440)
        try:
            if batch:
                resp = api.heartbeat(batch)
                self.outbox.remove([m["minute_ts"] for m in batch])
                log.info("heartbeat: %d accepted, %d duplicate, %d not counted, %d rejected",
                         resp["accepted"], resp["duplicates"], resp["not_counted"],
                         resp["rejected"])
                status = Status.parse(resp["status"])
            else:
                status = Status.parse(api.state())
            if status.config_version != self.config_version:
                self._refresh_config(api, status.config_version)
        except Unauthorized as exc:
            log.error("Backend rejected the device token: %s", exc)
            with self._lock:
                self.revoked = True
            return
        except Unavailable as exc:
            log.warning("Backend unavailable: %s", exc)
            with self._lock:
                self.online = False
            return
        except ApiError as exc:
            log.error("Backend error: %s", exc)
            if batch and exc.status in (400, 409, 422):
                # A batch the server will never accept would block the queue forever.
                self.outbox.remove([m["minute_ts"] for m in batch])
            return
        finally:
            self.outbox.prune(now)
        with self._lock:
            self.status, self.status_at = status, now
            self.online, self.last_sync = True, now

    def _refresh_config(self, api: ApiClient, version: int) -> None:
        values = api.settings()["values"]
        rules = api.rules()
        self._apply_remote({"config_version": version, "settings": values, "rules": rules})
        if self._persist:
            cfgmod.save_cache({"config_version": version, "settings": values, "rules": rules},
                              self._cache_path)
        log.info("config v%d: %d rule(s)", version, len(rules))

    def _apply_remote(self, data: dict) -> None:
        s = data.get("settings") or {}
        vc = VerifierConfig()
        self.verifier.config = VerifierConfig(
            sample_seconds=int(s.get("face_sample_seconds", vc.sample_seconds)),
            presence_ratio=float(s.get("face_presence_ratio", vc.presence_ratio)),
            grace_seconds=int(s.get("face_grace_seconds", vc.grace_seconds)),
        )
        self.rules = RuleSet.from_api(data.get("rules") or [])
        self.config_version = data.get("config_version")

    def _load_cache(self) -> None:
        if not self._persist:
            return
        cached = cfgmod.load_cache(self._cache_path)
        if cached:
            self._apply_remote(cached)

    # --- UI --------------------------------------------------------------------

    def snapshot(self) -> Snapshot:
        with self._lock:
            return Snapshot(
                paired=self.cfg.paired, device_name=self.cfg.device_name,
                server_url=self.cfg.server_url, status=self.status,
                online=self.online, revoked=self.revoked, paused=self.paused,
                tracking=self.tracking, verdict=self.verdict, reason=self.reason,
                face=self.face, camera_error=getattr(self.faces, "error", None),
                held_back=self.verifier.held_back, outbox=self.outbox.count(),
                rules=len(self.rules), last_sync=self.last_sync,
            )
