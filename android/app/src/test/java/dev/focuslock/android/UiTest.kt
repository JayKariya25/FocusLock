package dev.focuslock.android

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.assertTextContains
import androidx.compose.ui.test.assertTextEquals
import androidx.compose.ui.test.junit4.v2.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextInput
import androidx.test.ext.junit.runners.AndroidJUnit4
import dev.focuslock.android.core.ServerClock
import dev.focuslock.android.data.SyncSnapshot
import dev.focuslock.android.data.api.ApiJson
import dev.focuslock.android.data.api.ContactOut
import dev.focuslock.android.data.api.MonthlyReportOut
import dev.focuslock.android.data.api.SettingsOut
import dev.focuslock.android.data.api.StatusOut
import dev.focuslock.android.lock.LockDecision
import dev.focuslock.android.lock.LockState
import dev.focuslock.android.ui.OtpUi
import dev.focuslock.android.ui.RevokedScreen
import dev.focuslock.android.ui.PairScreen
import dev.focuslock.android.ui.PairUi
import dev.focuslock.android.ui.ReportScreen
import dev.focuslock.android.ui.ReportUi
import dev.focuslock.android.ui.StatusScreen
import dev.focuslock.android.ui.theme.FocusLockTheme
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import java.time.Instant

@RunWith(AndroidJUnit4::class)
class UiTest {
    @get:Rule val compose = createComposeRule()

    private fun snapshot(json: String, offline: Boolean = false, offsetMs: Long = 0) = SyncSnapshot(
        status = ApiJson.decodeFromString<StatusOut>(json),
        statusAt = T0,
        clock = ServerClock(offsetMs),
        settings = ApiJson.decodeFromString<SettingsOut>(settingsJson()),
        contacts = ApiJson.decodeFromString<List<ContactOut>>(contactsJson("Mom" to "+919812345678")),
        lastContactAt = T0,
        lastError = if (offline) "timeout" else null,
    )

    private fun showStatus(
        snap: SyncSnapshot, otp: OtpUi = OtpUi(), now: Instant = T0, lock: LockState = LockState(),
        debug: Boolean = false, onRedeem: (String) -> Unit = {}, onSetUpCalls: () -> Unit = {},
        callBlocked: Boolean = false, onOpenReport: () -> Unit = {},
    ) {
        compose.setContent {
            FocusLockTheme {
                StatusScreen(
                    snapshot = snap, pendingEvents = 0, refreshing = false, otp = otp,
                    deviceName = "Pixel 8", serverUrl = "http://10.0.2.2:8000", debug = debug, now = now,
                    lock = lock,
                    onRefresh = {}, onRedeem = onRedeem, onOtpEdited = {}, onForget = {},
                    onSetUpCalls = onSetUpCalls, callBlocked = callBlocked, onOpenReport = onOpenReport,
                )
            }
        }
    }

    @Test fun pairButtonNeedsACompleteCode() {
        var paired: Triple<String, String, String>? = null
        compose.setContent {
            FocusLockTheme {
                PairScreen("http://10.0.2.2:8000", "Pixel 8", PairUi()) { u, c, n -> paired = Triple(u, c, n) }
            }
        }
        compose.onNodeWithText("Pair phone").assertIsNotEnabled()
        compose.onNodeWithTag("pairing-code").performTextInput("abcdefgh")
        compose.onNodeWithText("Pair phone").assertIsEnabled().performClick()
        // Capitalised as typed; the dash is display-only and the VM normalises anyway.
        assertEquals(Triple("http://10.0.2.2:8000", "ABCDEFGH", "Pixel 8"), paired)
    }

    @Test fun pairErrorIsShown() {
        compose.setContent {
            FocusLockTheme { PairScreen("", "Pixel 8", PairUi(error = "That code is invalid or expired.")) { _, _, _ -> } }
        }
        compose.onNodeWithText("That code is invalid or expired.").assertIsDisplayed()
    }

    @Test fun lockedShowsProgressAndTheCodeEntry() {
        var redeemed: String? = null
        showStatus(snapshot(statusJson(debtRequired = 60, debtDone = 30, targetDone = 0)), onRedeem = { redeemed = it })
        compose.onNodeWithText("Locked — study in progress").assertIsDisplayed()
        compose.onNodeWithText("Yesterday's debt").assertIsDisplayed()
        compose.onNodeWithText("0:30 / 1:00").assertIsDisplayed()
        compose.onNodeWithText("Unlock").assertIsNotEnabled()
        compose.onNodeWithTag("otp-field").performTextInput("12a3456")
        compose.onNodeWithText("Unlock").performScrollTo().assertIsEnabled().performClick()
        assertEquals("123456", redeemed)
    }

    @Test fun unlockedHidesTheCodeEntry() {
        showStatus(snapshot(statusJson(locked = false, reason = "TARGET_MET", dayStatus = "MET", targetDone = 420)))
        compose.onNodeWithText("Unlocked — target met").assertIsDisplayed()
        compose.onNodeWithTag("otp-field").assertDoesNotExist()
        compose.onNodeWithText("Yesterday's debt").assertDoesNotExist()
    }

    @Test fun pendingDayWaitsForStartDay() {
        showStatus(snapshot(statusJson(locked = false, reason = "NOT_STARTED", dayStatus = "PENDING")))
        compose.onNodeWithTag("day-start").performScrollTo()
            .assertTextEquals("Starts when you press Start Day on the dashboard.")
        compose.onNodeWithTag("tomorrow-start").assertDoesNotExist()
    }

    @Test fun scheduledStartsAreShown() {
        showStatus(snapshot(statusJson(
            locked = false, reason = "NOT_STARTED", dayStatus = "PENDING",
            scheduledStartAt = "2026-12-15T04:30:00Z", tomorrowStartAt = "2026-12-16T01:30:00Z",
        )))
        compose.onNodeWithTag("day-start").performScrollTo()
            .assertTextEquals("Starts at 10:00 (set on the dashboard), or earlier if you press Start Day.")
        compose.onNodeWithTag("tomorrow-start").performScrollTo().assertTextEquals("Tomorrow starts at 07:00.")
    }

    @Test fun emergencyWindowCountsDownOnServerTime() {
        // Phone clock is 60 s behind the server; 10 min left by server time.
        val snap = snapshot(
            statusJson(locked = false, reason = "EMERGENCY_UNLOCK", unlockedUntil = "2026-12-15T06:10:00Z"),
            offsetMs = 60_000,
        )
        showStatus(snap, now = T0.minusSeconds(60))
        compose.onNodeWithTag("emergency-countdown")
            .assertTextContains("Relocks at 11:40 (in 10:00)", substring = true)
    }

    @Test fun wrongCodeMessage() {
        showStatus(snapshot(statusJson()), otp = OtpUi(error = "Wrong code. 4 attempts left."))
        compose.onNodeWithTag("otp-error").assertTextContains("Wrong code. 4 attempts left.")
    }

    @Test fun offlineBannerShowsWhenTheStatusIsFrom() {
        showStatus(snapshot(statusJson(), offline = true), now = T0.plusSeconds(1800))
        compose.onNodeWithTag("offline-banner").assertIsDisplayed()
        compose.onNodeWithText("showing status from 11:30 (30 min ago)", substring = true).assertIsDisplayed()
        compose.onNodeWithTag("sync-footer").assertTextContains("Synced 11:30")
    }

    // --- Phase 5: lock ----------------------------------------------------------------------

    @Test fun withoutDeviceOwnerSaysTheLockIsNotSetUp() {
        showStatus(snapshot(statusJson()))
        compose.onNodeWithTag("not-owner-banner").assertIsDisplayed()
        compose.onNodeWithTag("open-dialer").assertDoesNotExist()
    }

    @Test fun lockedAsOwnerOffersThePhoneApp() {
        showStatus(snapshot(statusJson()), lock = LockState(LockDecision.Locked, deviceOwner = true))
        compose.onNodeWithTag("not-owner-banner").assertDoesNotExist()
        compose.onNodeWithTag("open-dialer").performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("No payment app is set", substring = true).assertExists()
    }

    @Test fun forgetIsHiddenWhileLocked() {
        showStatus(snapshot(statusJson()), lock = LockState(LockDecision.Locked, deviceOwner = true), debug = true)
        compose.onNodeWithText("⋮").performClick()
        compose.onNodeWithText("Forget pairing (debug)").assertDoesNotExist()
    }

    @Test fun emergencyWindowOverShowsLockedBeforeTheServerConfirms() {
        val snap = snapshot(statusJson(locked = false, reason = "EMERGENCY_UNLOCK", unlockedUntil = "2026-12-15T06:10:00Z"))
        showStatus(snap, now = T0.plusSeconds(700), lock = LockState(LockDecision.Locked, deviceOwner = true))
        compose.onNodeWithText("Locked again: the emergency window is over").assertIsDisplayed()
        compose.onNodeWithTag("emergency-countdown").assertDoesNotExist()
        compose.onNodeWithTag("otp-field").assertExists()
    }

    @Test fun scheduledStartShowsLockedBeforeTheServerConfirms() {
        val snap = snapshot(statusJson(
            locked = false, reason = "NOT_STARTED", dayStatus = "PENDING", scheduledStartAt = "2026-12-15T06:05:00Z",
        ))
        showStatus(snap, now = T0.plusSeconds(400), lock = LockState(LockDecision.Locked, deviceOwner = true))
        compose.onNodeWithText("Locked: the day started at the time you set").assertIsDisplayed()
        compose.onNodeWithTag("otp-field").assertExists()
    }

    @Test fun failsafeBannerAndNoCodeEntry() {
        showStatus(snapshot(statusJson(), offline = true), lock = LockState(LockDecision.Failsafe, deviceOwner = true))
        compose.onNodeWithTag("failsafe-banner").assertIsDisplayed()
        compose.onNodeWithText("Failsafe unlock").assertIsDisplayed()
        compose.onNodeWithTag("otp-field").assertDoesNotExist()
    }

    @Test fun lockScreenListsEmergencyContactsWithACallButton() {
        showStatus(snapshot(statusJson()), lock = LockState(LockDecision.Locked, deviceOwner = true, callFiltering = true))
        compose.onNodeWithTag("contacts-card").performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("Mom").assertIsDisplayed()
        compose.onNodeWithTag("call-contact-1").assertIsDisplayed()
        compose.onNodeWithText("call #2 within 3 min rings through", substring = true).assertExists()
        compose.onNodeWithTag("call-setup").assertDoesNotExist()
        compose.onNodeWithTag("call-filter-off").assertDoesNotExist()
    }

    @Test fun noContactsCardWithoutTheLock() {
        showStatus(snapshot(statusJson(locked = false, reason = "TARGET_MET", dayStatus = "MET")),
            lock = LockState(LockDecision.Unlocked, deviceOwner = true, callFiltering = true))
        compose.onNodeWithTag("contacts-card").assertDoesNotExist()
    }

    @Test fun unlockedWithoutCallRolesOffersToTurnFilteringOn() {
        var asked = false
        showStatus(snapshot(statusJson(locked = false, reason = "TARGET_MET", dayStatus = "MET")),
            lock = LockState(LockDecision.Unlocked, deviceOwner = true), onSetUpCalls = { asked = true })
        compose.onNodeWithTag("call-setup").performScrollTo().performClick()
        assertEquals(true, asked)
    }

    @Test fun blockedCallIsExplained() {
        showStatus(snapshot(statusJson()), lock = LockState(LockDecision.Locked, deviceOwner = true, callFiltering = true),
            callBlocked = true)
        compose.onNodeWithTag("call-blocked-banner").assertIsDisplayed()
        compose.onNodeWithText("can't be called while the phone is locked", substring = true).assertExists()
    }

    @Test fun lockedWithoutCallRolesWarns() {
        showStatus(snapshot(statusJson()), lock = LockState(LockDecision.Locked, deviceOwner = true))
        compose.onNodeWithTag("call-filter-off").assertIsDisplayed()
        compose.onNodeWithTag("call-setup").assertDoesNotExist()
    }

    @Test fun revokedScreenOffersRemovingDeviceOwnerWithConfirmation() {
        var removed = false
        compose.setContent { FocusLockTheme { RevokedScreen(onPairAgain = {}, onRemoveOwner = { removed = true }) } }
        compose.onNodeWithTag("remove-owner").performClick()
        assertEquals(false, removed)
        compose.onNodeWithText("Remove").performClick()
        assertEquals(true, removed)
    }

    // --- monthly report (Phase 7) ----------------------------------------------------------------

    private fun showReport(
        ui: ReportUi, onMonth: (String) -> Unit = {}, onRetry: () -> Unit = {}, onClose: () -> Unit = {},
    ) {
        compose.setContent {
            FocusLockTheme { ReportScreen(ui, onClose = onClose, onMonth = onMonth, onRetry = onRetry) }
        }
    }

    private fun report(json: String = reportJson()) =
        ReportUi(open = true, data = ApiJson.decodeFromString<MonthlyReportOut>(json))

    @Test fun reportOpensFromTheLockScreen() {
        var opened = false
        showStatus(snapshot(statusJson()), lock = LockState(LockDecision.Locked, deviceOwner = true, callFiltering = true),
            onOpenReport = { opened = true })
        compose.onNodeWithTag("open-report").performScrollTo().performClick()
        assertEquals(true, opened)
    }

    @Test fun reportShowsTheMonth() {
        var closed = false
        showReport(report(), onClose = { closed = true })
        compose.onNodeWithTag("report-month").assertTextContains("December 2026")
        compose.onNodeWithText("14 h 30 min").assertIsDisplayed() // studied
        compose.onNodeWithText("6 h 30 min a day on average").assertIsDisplayed()
        compose.onNodeWithText("1 / 2").assertIsDisplayed()
        compose.onNodeWithTag("report-chart").assertExists()
        compose.onNodeWithText("Best day Tue 1 Dec (7 h)", substring = true).performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("Landlord called about a water leak").performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("leetcode.com  (site)").performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("Today · 1:30 / 8:00").performScrollTo().assertIsDisplayed()
        compose.onNodeWithTag("report-failsafe-banner").assertDoesNotExist()
        compose.onNodeWithTag("report-close").performClick()
        assertEquals(true, closed)
    }

    @Test fun reportMonthButtonsStayWithinTheData() {
        val asked = mutableListOf<String>()
        var ui by mutableStateOf(report())
        compose.setContent {
            FocusLockTheme { ReportScreen(ui, onClose = {}, onMonth = { asked += it }, onRetry = {}) }
        }
        compose.onNodeWithTag("report-next").assertIsNotEnabled() // can't go past this month
        compose.onNodeWithTag("report-prev").assertIsEnabled().performClick()
        assertEquals(listOf("2026-11"), asked)

        ui = report(reportJson(month = "2026-11", empty = true))
        compose.onNodeWithTag("report-prev").assertIsNotEnabled() // the first month with data
        compose.onNodeWithTag("report-next").assertIsEnabled()
        compose.onNodeWithText("No study days in November 2026.").assertIsDisplayed()
    }

    @Test fun reportPutsFailsafesUpFront() {
        showReport(report(reportJson(failsafes = 2)))
        compose.onNodeWithTag("report-failsafe-banner").assertIsDisplayed()
        compose.onNodeWithText("Failsafe unlocked the phone 2 times", substring = true).assertIsDisplayed()
        compose.onNodeWithText("2 Dec, 13:10 – still unlocked").performScrollTo().assertIsDisplayed()
    }

    @Test fun reportOfflineOffersRetry() {
        var retried = false
        showReport(ReportUi(open = true, error = "Can't reach the server."), onRetry = { retried = true })
        compose.onNodeWithTag("report-error").assertIsDisplayed()
        compose.onNodeWithText("Try again").performClick()
        assertEquals(true, retried)
    }
}
