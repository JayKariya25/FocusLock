package dev.focuslock.android

import dev.focuslock.android.data.api.ApiJson
import dev.focuslock.android.data.api.StatusOut
import dev.focuslock.android.lock.FailsafeMeter
import dev.focuslock.android.lock.FailsafeState
import dev.focuslock.android.lock.LockDecision
import dev.focuslock.android.lock.LockPolicy
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Duration
import java.time.Instant

class LockPolicyTest {
    private fun status(json: String): StatusOut = ApiJson.decodeFromString(json)
    private fun min(m: Long) = Duration.ofMinutes(m)

    @Test fun followsTheBackend() {
        assertTrue(LockPolicy.expectLocked(status(statusJson(locked = true)), T0))
        assertFalse(LockPolicy.expectLocked(status(statusJson(locked = false, reason = "TARGET_MET", dayStatus = "MET")), T0))
        assertFalse(LockPolicy.expectLocked(null, T0))
    }

    @Test fun emergencyWindowEndsOnServerTime() {
        val s = status(statusJson(locked = false, reason = "EMERGENCY_UNLOCK", unlockedUntil = "2026-12-15T06:30:00Z"))
        assertFalse(LockPolicy.expectLocked(s, T0 + min(29)))
        assertTrue(LockPolicy.expectLocked(s, T0 + min(30)))
    }

    @Test fun pendingDayWithoutAStartTimeNeverLocksOnItsOwn() {
        val s = status(statusJson(locked = false, reason = "NOT_STARTED", dayStatus = "PENDING"))
        assertNull(s.day.scheduledStartAt)
        for (h in listOf(0L, 3L, 12L)) assertFalse(LockPolicy.expectLocked(s, T0 + min(h * 60)))
    }

    @Test fun scheduledStartLocksLocally() {
        val base = status(statusJson(locked = false, reason = "NOT_STARTED", dayStatus = "PENDING"))
        val s = base.copy(day = base.day.copy(scheduledStartAt = T0 + min(60)))
        assertFalse(LockPolicy.expectLocked(s, T0))
        assertTrue(LockPolicy.expectLocked(s, T0 + min(60)))
        // After the day ends nothing is predicted: tomorrow may have no debt.
        assertFalse(LockPolicy.expectLocked(s, s.day.endsAt))
    }

    @Test fun decide() {
        val locked = status(statusJson(locked = true))
        assertEquals(LockDecision.Off, LockPolicy.decide(false, locked, T0, false))
        assertEquals(LockDecision.Locked, LockPolicy.decide(true, locked, T0, false))
        assertEquals(LockDecision.Failsafe, LockPolicy.decide(true, locked, T0, true))
        val met = status(statusJson(locked = false, reason = "TARGET_MET", dayStatus = "MET"))
        // A failsafe still running doesn't matter when the phone would be unlocked anyway.
        assertEquals(LockDecision.Unlocked, LockPolicy.decide(true, met, T0, true))
        assertEquals(LockDecision.Unlocked, LockPolicy.decide(true, null, T0, false))
    }
}

class FailsafeMeterTest {
    private val m = 60_000L

    @Test fun countsUptimeBetweenTicks() {
        var s = FailsafeMeter.tick(FailsafeState(), elapsedNow = 10 * m, bootCount = 1, lastContact = 111)
        assertEquals(0, s.offlineMs)
        s = FailsafeMeter.tick(s, 70 * m, 1, 111)
        s = FailsafeMeter.tick(s, 100 * m, 1, 111)
        assertEquals(90 * m, s.offlineMs)
    }

    @Test fun contactResetsIt() {
        var s = FailsafeState(offlineMs = 120 * m, lastTickElapsed = 0, bootCount = 1, lastContactSeen = 111)
        s = FailsafeMeter.tick(s, 5 * m, 1, lastContact = 222)
        assertEquals(0, s.offlineMs)
        assertEquals(222L, s.lastContactSeen)
    }

    @Test fun rebootKeepsTheTotalAndAddsUptimeSinceBoot() {
        val before = FailsafeState(offlineMs = 100 * m, lastTickElapsed = 500 * m, bootCount = 1, lastContactSeen = 111)
        val after = FailsafeMeter.tick(before, elapsedNow = 3 * m, bootCount = 2, lastContact = 111)
        assertEquals(103 * m, after.offlineMs)
    }

    @Test fun rebootDetectedWithoutBootCount() {
        val before = FailsafeState(offlineMs = 10 * m, lastTickElapsed = 500 * m, bootCount = -1, lastContactSeen = 1)
        assertEquals(12 * m, FailsafeMeter.tick(before, 2 * m, -1, 1).offlineMs)
    }

    @Test fun firstTickStartsAtZero() {
        assertEquals(0, FailsafeMeter.tick(FailsafeState(), 999 * m, 1, null).offlineMs)
    }
}
