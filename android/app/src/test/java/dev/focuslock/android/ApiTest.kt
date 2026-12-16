package dev.focuslock.android

import dev.focuslock.android.data.api.ApiException
import dev.focuslock.android.data.api.ApiJson
import dev.focuslock.android.data.api.EventSyncIn
import dev.focuslock.android.data.api.FailsafeIn
import dev.focuslock.android.data.api.SettingsOut
import dev.focuslock.android.data.api.StatusOut
import dev.focuslock.android.data.api.toApiException
import dev.focuslock.android.ui.otpError
import dev.focuslock.android.ui.pairError
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Instant
import java.time.LocalDate

class DtoTest {
    @Test fun parsesTheBackendStatusShape() {
        val s = ApiJson.decodeFromString<StatusOut>(statusJson(debtRequired = 60, debtDone = 60, targetDone = 30))
        assertEquals(Instant.parse("2026-12-15T06:00:00Z"), s.serverTime)
        assertEquals(LocalDate.of(2026, 12, 15), s.day.studyDate)
        assertEquals("ACTIVE", s.day.status)
        assertEquals(480, s.progress.required)
        assertEquals(60, s.progress.debt.done)
        assertTrue(s.lock.locked)
        assertNull(s.lock.unlockedUntil)
        assertNull(s.day.metAt)
    }

    @Test fun acceptsOffsetTimestampsAndIgnoresUnknownFields() {
        val json = statusJson(serverTime = "2026-12-15T11:30:00+05:30")
            .replace("\"finalizing\": false,", "\"finalizing\": false, \"new_field\": 1,")
        assertEquals(Instant.parse("2026-12-15T06:00:00Z"), ApiJson.decodeFromString<StatusOut>(json).serverTime)
    }

    @Test fun settingsKeepOnlyWhatThePhoneUses() {
        val s = ApiJson.decodeFromString<SettingsOut>(settingsJson())
        assertEquals("Asia/Kolkata", s.values.timezone)
        assertEquals(180, s.values.failsafeMinutes)
        assertNull(s.values.paymentAppPackage)
    }

    @Test fun eventSyncUsesSnakeCaseAndUtc() {
        val body = EventSyncIn(failsafeUnlocks = listOf(FailsafeIn("id-1", Instant.parse("2026-12-15T06:00:00Z"))))
        val json = ApiJson.encodeToString(body)
        assertEquals(
            // Empty lists and nulls are omitted; the backend defaults them.
            """{"failsafe_unlocks":[{"client_event_id":"id-1","started_at":"2026-12-15T06:00:00Z"}]}""",
            json,
        )
    }
}

class ErrorMappingTest {
    @Test fun domainError() {
        val e = toApiException(400, errorJson("invalid_code", "Wrong code.", "\"attempts_left\": 3"))
        e as ApiException.Rejected
        assertEquals("invalid_code", e.code)
        assertEquals(3, e.extraInt("attempts_left"))
        assertEquals("Wrong code. 3 attempts left.", otpError(e))
    }

    @Test fun validationError() {
        val e = toApiException(422, """{"detail": [{"loc": ["body", "code"], "msg": "String should match pattern"}]}""")
        e as ApiException.Rejected
        assertEquals("validation_error", e.code)
        assertEquals("String should match pattern", e.message)
    }

    @Test fun unauthorisedAndServerErrors() {
        assertTrue(toApiException(401, errorJson("device_revoked", "unpaired")) is ApiException.Unauthorized)
        assertTrue(toApiException(503, "<html>") is ApiException.Unavailable)
        val garbage = toApiException(404, "not json")
        assertEquals("http_404", (garbage as ApiException.Rejected).code)
    }

    @Test fun otpMessages() {
        assertEquals("Wrong code. 1 attempt left.",
            otpError(toApiException(400, errorJson("invalid_code", "Wrong code.", "\"attempts_left\": 1"))))
        assertEquals("Too many wrong attempts. Request a new code on the dashboard.",
            otpError(toApiException(400, errorJson("too_many_attempts", "x", "\"attempts_left\": 0"))))
        assertTrue(otpError(ApiException.Unavailable("timeout")).startsWith("No connection"))
    }

    @Test fun pairMessages() {
        assertTrue(pairError(toApiException(400, errorJson("invalid_pairing_code", "x"))).contains("invalid or expired"))
        assertFalse(pairError(ApiException.Unavailable("x")).isEmpty())
    }
}
