package dev.focuslock.android

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.assertTextContains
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
import dev.focuslock.android.data.api.SettingsOut
import dev.focuslock.android.data.api.StatusOut
import dev.focuslock.android.lock.LockDecision
import dev.focuslock.android.lock.LockState
import dev.focuslock.android.ui.OtpUi
import dev.focuslock.android.ui.RevokedScreen
import dev.focuslock.android.ui.PairScreen
import dev.focuslock.android.ui.PairUi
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
        callBlocked: Boolean = false,
    ) {
        compose.setContent {
            FocusLockTheme {
                StatusScreen(
                    snapshot = snap, pendingEvents = 0, refreshing = false, otp = otp,
                    deviceName = "Pixel 8", serverUrl = "http://10.0.2.2:8000", debug = debug, now = now,
                    lock = lock,
                    onRefresh = {}, onRedeem = onRedeem, onOtpEdited = {}, onForget = {},
                    onSetUpCalls = onSetUpCalls, callBlocked = callBlocked,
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
}
