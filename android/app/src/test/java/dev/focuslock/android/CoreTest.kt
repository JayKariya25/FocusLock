package dev.focuslock.android

import dev.focuslock.android.core.Format
import dev.focuslock.android.core.Labels
import dev.focuslock.android.core.PairingInput
import dev.focuslock.android.core.ServerClock
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Duration
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

class FormatTest {
    @Test fun minutes() {
        assertEquals("0 min", Format.minutes(0))
        assertEquals("45 min", Format.minutes(45))
        assertEquals("2 h", Format.minutes(120))
        assertEquals("1 h 30 min", Format.minutes(90))
    }

    @Test fun hm() {
        assertEquals("0:05", Format.hm(5))
        assertEquals("7:00", Format.hm(420))
    }

    @Test fun timeUsesTheAccountZoneNotThePhones() {
        val t = Instant.parse("2026-12-15T03:00:00Z")
        assertEquals("08:30", Format.time(t, ZoneId.of("Asia/Kolkata")))
        assertEquals("03:00", Format.time(t, ZoneId.of("UTC")))
    }

    @Test fun date() {
        assertEquals("Tue 15 Dec", Format.date(LocalDate.of(2026, 12, 15)))
    }

    @Test fun countdownRoundsUpAndNeverGoesNegative() {
        assertEquals("12:03", Format.countdown(Duration.ofSeconds(723)))
        assertEquals("0:01", Format.countdown(Duration.ofMillis(200)))
        assertEquals("0:00", Format.countdown(Duration.ofSeconds(-5)))
    }

    @Test fun ago() {
        val now = Instant.parse("2026-12-15T12:00:00Z")
        assertEquals("just now", Format.ago(now.minusSeconds(30), now))
        assertEquals("5 min ago", Format.ago(now.minusSeconds(300), now))
        assertEquals("2 h ago", Format.ago(now.minusSeconds(7300), now))
    }

    @Test fun invalidZoneFallsBackToDevice() {
        assertEquals(ZoneId.systemDefault(), Format.zoneOrDefault("Not/AZone"))
        assertEquals(ZoneId.of("Asia/Kolkata"), Format.zoneOrDefault("Asia/Kolkata"))
    }

    @Test fun labelsMatchTheDashboard() {
        assertEquals("Locked — study in progress", Labels.lockReason("STUDY_REQUIRED"))
        assertEquals("Unlocked — emergency window", Labels.lockReason("EMERGENCY_UNLOCK"))
        assertEquals("SOMETHING_NEW", Labels.lockReason("SOMETHING_NEW"))
    }
}

class PairingInputTest {
    @Test fun codeIsNormalisedLikeTheBackend() {
        assertEquals("ABCDEFGH", PairingInput.normalizeCode(" abcd-efgh "))
        assertTrue(PairingInput.isCodeComplete("abcd efgh"))
        assertFalse(PairingInput.isCodeComplete("ABCD-EFG"))
    }

    @Test fun releaseBuildsRequireHttps() {
        assertTrue(PairingInput.parseServerUrl("http://10.0.2.2:8000", allowCleartext = true).isSuccess)
        val refused = PairingInput.parseServerUrl("http://10.0.2.2:8000", allowCleartext = false)
        assertEquals("Use an https:// URL", refused.exceptionOrNull()?.message)
        assertTrue(PairingInput.parseServerUrl("https://focuslock.example.com/", false).isSuccess)
    }

    @Test fun rejectsGarbageUrls() {
        assertTrue(PairingInput.parseServerUrl("", true).isFailure)
        assertTrue(PairingInput.parseServerUrl("focuslock.example.com", true).isFailure)
        assertTrue(PairingInput.parseServerUrl("ftp://x.com", true).isFailure)
        assertTrue(PairingInput.parseServerUrl("https://x.com/?a=1", true).isFailure)
    }

    @Test fun name() {
        assertTrue(PairingInput.isValidName("Pixel 8"))
        assertFalse(PairingInput.isValidName("   "))
    }
}

class ServerClockTest {
    @Test fun offsetIsMeasuredFromTheRequestMidpoint() {
        val sent = Instant.parse("2026-12-15T06:00:00Z")
        val received = sent.plusMillis(400)
        // Server says 06:01:00.2 at the midpoint (06:00:00.2) → phone is 60 s behind.
        val clock = ServerClock.estimate(Instant.parse("2026-12-15T06:01:00.200Z"), sent, received)
        assertEquals(60_000, clock.offsetMillis)
        assertEquals(Instant.parse("2026-12-15T06:02:00Z"), clock.now(Instant.parse("2026-12-15T06:01:00Z")))
    }
}
