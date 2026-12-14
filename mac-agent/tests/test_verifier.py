from focuslock_agent.rules import Verdict
from focuslock_agent.verifier import (
    MinuteState,
    MinuteVerifier,
    Sample,
    VerifierConfig,
    classify_minute,
)
from tests.helpers import ALL, HALF, NONE, VSCODE, at, close, feed

G, N, B = Verdict.GOOD, Verdict.NEUTRAL, Verdict.BLOCKED
DEFAULT = VerifierConfig()


def samples(faces, verdicts=None, minute=0):
    return [Sample(at(minute, 8 * i), (verdicts or [G] * len(faces))[i], f, *VSCODE)
            for i, f in enumerate(faces)]


def state(faces, verdicts=None, cfg=DEFAULT):
    return classify_minute(at(0), samples(faces, verdicts), cfg).state


# --- one minute on its own ---------------------------------------------------------

def test_all_good_with_face_is_verified():
    m = classify_minute(at(0), samples(ALL), VerifierConfig())
    assert m.state is MinuteState.VERIFIED
    assert m.face_ratio == 100
    assert (m.app_bundle_id, m.app_name, m.domain) == VSCODE


def test_face_threshold_is_70_percent():
    assert state([True] * 6 + [False] * 2) is MinuteState.VERIFIED   # 75 %
    assert state([True] * 5 + [False] * 3) is MinuteState.CANDIDATE  # 62.5 %


def test_presence_ratio_comes_from_settings():
    strict = VerifierConfig(presence_ratio=0.9)
    assert state([True] * 7 + [False], cfg=strict) is MinuteState.CANDIDATE  # 87.5 %


def test_a_single_blocked_sample_voids_the_minute():
    assert state(ALL, [G] * 7 + [B]) is MinuteState.REJECTED


def test_activity_must_be_allowed_in_70_percent_of_expected_samples():
    # expected = 60 // 8 = 7 → need ceil(4.9) = 5 good samples
    assert state(ALL, [G] * 5 + [N] * 3) is MinuteState.VERIFIED
    assert state(ALL, [G] * 4 + [N] * 4) is MinuteState.REJECTED


def test_missing_samples_count_against_the_minute():
    # Agent paused / Mac asleep for most of the minute: 3 perfect samples aren't enough.
    assert state([True] * 3) is MinuteState.REJECTED


def test_payload_contains_only_minute_data():
    m = classify_minute(at(0), samples(ALL), VerifierConfig())
    assert set(m.payload()) == {"minute_ts", "face_ratio", "app_bundle_id", "app_name",
                                "domain"}
    assert m.payload()["minute_ts"] == "2026-12-12T04:00:00+00:00"


# --- streaming + grace -------------------------------------------------------------

def run(pattern, cfg=DEFAULT):
    """Feed consecutive minutes; pattern items are face lists or 'BLOCK'/'SKIP'."""
    v = MinuteVerifier(cfg)
    released = []
    for i, p in enumerate(pattern):
        if p == "SKIP":
            released += close(v, i)
            continue
        if p == "BLOCK":
            released += feed(v, i, ALL, [B] + [G] * 7)
        else:
            released += feed(v, i, p)
        released += close(v, i)
    return released, v


def test_verified_minutes_are_released_when_the_minute_ends():
    v = MinuteVerifier()
    assert feed(v, 0, ALL) == []
    assert close(v, 0) == [0]


def test_short_face_gap_is_bridged():
    # Face last seen 0:56, back at 2:00 → 64 s gap < 120 s → minute 1 counts.
    released, _ = run([ALL, NONE, ALL])
    assert released == [0, 1, 2]


def test_candidate_is_held_back_until_resolved():
    v = MinuteVerifier()
    feed(v, 0, ALL)
    close(v, 0)
    feed(v, 1, NONE)
    assert close(v, 1) == []
    assert v.held_back == 1
    feed(v, 2, ALL)
    assert close(v, 2) == [1, 2]
    assert v.held_back == 0


def test_gap_of_two_minutes_or_more_drops_the_whole_gap():
    # 0:56 → 3:00 = 124 s ≥ 120 s: neither absent minute counts (strict, retroactive).
    released, _ = run([ALL, NONE, NONE, ALL])
    assert released == [0, 3]


def test_sporadic_face_for_two_minutes_is_bridged():
    released, _ = run([ALL, HALF, HALF, ALL])
    assert released == [0, 1, 2, 3]


def test_run_longer_than_grace_is_dropped_even_with_sporadic_face():
    # 3 low-face minutes > 120 s of grace — the 70 % rule can't be dodged by bridging.
    released, _ = run([ALL, HALF, HALF, HALF, ALL])
    assert released == [0, 4]


def test_grace_never_starts_a_session():
    released, _ = run([HALF, ALL])
    assert released == [1]


def test_grace_needs_a_verified_minute_after_the_gap():
    released, v = run([ALL, HALF, "BLOCK", ALL])
    assert released == [0, 3]


def test_minute_without_samples_breaks_the_session():
    released, _ = run([ALL, "SKIP", HALF, ALL])
    assert released == [0, 3]


def test_run_expires_while_paused():
    v = MinuteVerifier()
    feed(v, 0, ALL)
    close(v, 0)
    feed(v, 1, NONE)
    close(v, 1)
    assert v.held_back == 1
    v.tick(at(2, 59))  # paused: no samples, only ticks; gap 0:56 → 2:59 > 120 s
    assert v.held_back == 0


def test_face_returning_mid_minute_keeps_the_run_alive():
    v = MinuteVerifier()
    feed(v, 0, ALL)
    close(v, 0)
    feed(v, 1, NONE)
    close(v, 1)
    # Minute 2: away until 2:16, then back (6/8 samples = 75 % → verified).
    faces = [False, False, True, True, True, True, True, True]
    released = []
    for i, f in enumerate(faces):
        released += [m.minute_ts for m in v.add(Sample(at(2, 8 * i), G, f, *VSCODE))]
        v.tick(at(2, 8 * i + 3))  # ticks between samples must not kill the run
    assert v.held_back == 1
    assert close(v, 2) == [1, 2]  # gap 0:56 → 2:16 = 80 s


def test_zero_grace_disables_bridging():
    released, _ = run([ALL, NONE, ALL], VerifierConfig(grace_seconds=0))
    assert released == [0, 2]


def test_blocked_minute_is_never_bridged():
    released, _ = run([ALL, "BLOCK", ALL])
    assert released == [0, 2]
