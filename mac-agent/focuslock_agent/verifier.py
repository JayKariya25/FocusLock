"""Turns 8-second samples into verified study minutes. Pure logic — fully unit-tested.

A minute is classified when it ends:
  REJECTED   any blocklisted sample, or an allowed app/domain in fewer than 70% of the
             expected samples (missing samples — paused, asleep — count against it)
  VERIFIED   activity OK and a face in ≥ face_presence_ratio of the samples
  CANDIDATE  activity OK but not enough face — may still count through the grace period

Face grace (strict, retroactive): a run of CANDIDATE minutes is counted only if
  * it directly follows a VERIFIED minute and is directly followed by one,
  * the run is no longer than face_grace_seconds (2 min → at most 2 minutes), and
  * no single face-absent stretch across it reaches face_grace_seconds.
Otherwise every minute of the run is dropped. So candidates are held back for up to ~2
minutes before being sent; verified minutes with no open run are released immediately.
"""

import math
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from focuslock_agent.rules import Verdict

MINUTE = timedelta(minutes=1)
ACTIVITY_RATIO = 0.70


@dataclass(frozen=True)
class VerifierConfig:
    sample_seconds: int = 8
    presence_ratio: float = 0.70
    grace_seconds: int = 120

    @property
    def expected_samples(self) -> int:
        return max(1, 60 // self.sample_seconds)


@dataclass(frozen=True)
class Sample:
    at: datetime  # aware, UTC
    verdict: Verdict
    face: bool
    app_bundle_id: str | None = None
    app_name: str | None = None
    domain: str | None = None


class MinuteState(StrEnum):
    VERIFIED = "VERIFIED"
    CANDIDATE = "CANDIDATE"
    REJECTED = "REJECTED"


@dataclass(frozen=True)
class Minute:
    minute_ts: datetime
    state: MinuteState
    face_ratio: int  # 0–100
    face_times: tuple[datetime, ...]
    app_bundle_id: str | None
    app_name: str | None
    domain: str | None

    @property
    def end(self) -> datetime:
        return self.minute_ts + MINUTE

    def payload(self) -> dict:
        """What leaves the Mac for this minute (POST /heartbeat). No images, ever."""
        return {
            "minute_ts": self.minute_ts.isoformat(),
            "face_ratio": self.face_ratio,
            "app_bundle_id": self.app_bundle_id,
            "app_name": self.app_name,
            "domain": self.domain,
        }


def floor_minute(at: datetime) -> datetime:
    return at.astimezone(UTC).replace(second=0, microsecond=0)


def classify_minute(minute_ts: datetime, samples: list[Sample], cfg: VerifierConfig) -> Minute:
    expected = cfg.expected_samples
    good = [s for s in samples if s.verdict is Verdict.GOOD]
    blocked = any(s.verdict is Verdict.BLOCKED for s in samples)
    faces = tuple(s.at for s in samples if s.face)
    face_ratio = len(faces) / max(len(samples), expected)

    top = Counter((s.app_bundle_id, s.app_name, s.domain) for s in good).most_common(1)
    bundle, name, domain = top[0][0] if top else (None, None, None)

    if blocked or len(good) < math.ceil(ACTIVITY_RATIO * expected):
        state = MinuteState.REJECTED
    elif face_ratio + 1e-9 >= cfg.presence_ratio:
        state = MinuteState.VERIFIED
    else:
        state = MinuteState.CANDIDATE
    return Minute(minute_ts, state, round(face_ratio * 100), faces, bundle, name, domain)


@dataclass
class MinuteVerifier:
    config: VerifierConfig = field(default_factory=VerifierConfig)
    _bucket_ts: datetime | None = None
    _bucket: list[Sample] = field(default_factory=list)
    _last: Minute | None = None    # last classified minute
    _anchor: Minute | None = None  # VERIFIED minute right before the open candidate run
    _run: list[Minute] = field(default_factory=list)

    @property
    def held_back(self) -> int:
        """Candidate minutes waiting to see whether the grace period bridges them."""
        return len(self._run)

    def add(self, sample: Sample) -> list[Minute]:
        """Feed one sample; returns minutes that are now verified and ready to send."""
        ready = self.tick(sample.at)
        ts = floor_minute(sample.at)
        if self._bucket_ts is None:
            self._bucket_ts = ts
        if ts == self._bucket_ts:
            self._bucket.append(sample)
        # A sample from an already-finished minute (clock went backwards) is dropped.
        return ready

    def tick(self, now: datetime) -> list[Minute]:
        """Close the current minute once it has ended (also called when not sampling)."""
        ready: list[Minute] = []
        if self._bucket_ts is not None and now >= self._bucket_ts + MINUTE:
            minute = classify_minute(self._bucket_ts, self._bucket, self.config)
            self._bucket_ts, self._bucket = None, []
            ready += self._resolve(minute)
        # A run can also die of old age without a new minute (e.g. agent paused).
        if self._run and self._gap_so_far(now) >= self.config.grace_seconds:
            self._drop_run()
        return ready

    # --- grace state machine -----------------------------------------------------

    def _resolve(self, m: Minute) -> list[Minute]:
        if self._last is not None and m.minute_ts != self._last.end:
            self._drop_run()  # minutes without samples in between break the session
        self._last = m

        if m.state is MinuteState.REJECTED:
            self._drop_run()
            return []

        if m.state is MinuteState.VERIFIED:
            out = self._run if self._run and self._bridged(m) else []
            self._run = []
            self._anchor = m
            return [*out, m]

        # CANDIDATE
        if self._anchor is None:
            return []  # grace only bridges a gap inside a session, never starts one
        self._run.append(m)
        too_long = len(self._run) * 60 > self.config.grace_seconds
        if too_long or self._gap_so_far(m.end) >= self.config.grace_seconds:
            self._drop_run()
        return []

    def _face_times(self) -> list[datetime]:
        assert self._anchor is not None
        times = list(self._anchor.face_times[-1:]) or [self._anchor.end]
        for r in self._run:
            times.extend(r.face_times)
        times.extend(s.at for s in self._bucket if s.face)  # minute still in progress
        return times

    def _gap_so_far(self, now: datetime) -> float:
        if self._anchor is None:
            return 0.0
        times = self._face_times()
        gaps = [(b - a).total_seconds() for a, b in zip(times, times[1:], strict=False)]
        return max([*gaps, (now - times[-1]).total_seconds()])

    def _bridged(self, closing: Minute) -> bool:
        times = self._face_times() + list(closing.face_times[:1] or [closing.minute_ts])
        gaps = [(b - a).total_seconds() for a, b in zip(times, times[1:], strict=False)]
        return max(gaps, default=0.0) < self.config.grace_seconds

    def _drop_run(self) -> None:
        self._run = []
        self._anchor = None
