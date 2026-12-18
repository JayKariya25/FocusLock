package dev.focuslock.android.call

import android.telecom.Call
import android.telecom.CallScreeningService
import android.telecom.TelecomManager
import android.util.Log
import dev.focuslock.android.FocusLockApp
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout

/**
 * Incoming calls (needs the call-screening role, see [CallRoles]). Android asks before the
 * phone rings; the rules are in [CallScreener].
 *
 * Fails open: if anything goes wrong, or the answer takes too long, the call rings. Missing an
 * emergency because of a bug is worse than one call getting through a lock.
 */
class FocusLockScreeningService : CallScreeningService() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    override fun onScreenCall(details: Call.Details) {
        val number = details.handle?.schemeSpecificPart
        val container = (application as FocusLockApp).container
        val screener = container.callScreener
        // Outgoing calls are shown here too, but can't be blocked here (that's
        // FocusLockRedirectionService's job); Android ignores the answer. Only logged.
        if (details.callDirection != Call.Details.DIRECTION_INCOMING) {
            respondToCall(details, ALLOW)
            container.appScope.launch {
                runCatching { screener.noteOutgoing(number) }.onFailure { Log.w(TAG, "Couldn't log a call", it) }
            }
            return
        }
        val callback = details.hasProperty(Call.Details.PROPERTY_EMERGENCY_CALLBACK_MODE)
        scope.launch {
            val decision = try {
                withTimeout(DEADLINE_MS) {
                    withContext(Dispatchers.IO) { screener.screenIncoming(number, callback) }
                }
            } catch (e: Exception) {
                Log.w(TAG, "Screening failed, letting the call ring", e)
                IncomingDecision(ring = true, locked = true)
            }
            respondToCall(details, if (decision.ring) ALLOW else SILENCE)
            // In the app's scope: Android may unbind this service as soon as it has the answer.
            if (decision.ring && decision.locked) container.appScope.launch { showIncomingCallScreen() }
        }
    }

    /**
     * Lock Task Mode hides notifications, and while the phone is in use the phone app shows an
     * incoming call only as a notification. So the call would ring with no way to answer it:
     * open the phone app's full call screen instead (it's on the Lock Task allowlist).
     */
    private suspend fun showIncomingCallScreen() {
        delay(SHOW_CALL_DELAY_MS) // the call has to reach the ringing state first
        try {
            getSystemService(TelecomManager::class.java).showInCallScreen(false)
        } catch (e: SecurityException) {
            Log.w(TAG, "Can't open the call screen (READ_PHONE_STATE not granted)", e)
        }
    }

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }

    private companion object {
        const val TAG = "FocusLockCalls"
        /** Android gives a screening service about 5 s. */
        const val DEADLINE_MS = 3_000L
        const val SHOW_CALL_DELAY_MS = 500L

        val ALLOW: CallResponse = CallResponse.Builder().build()

        /** Doesn't ring. Kept in the phone's call log (Android lists it as "blocked"). */
        val SILENCE: CallResponse = CallResponse.Builder()
            .setDisallowCall(true)
            .setRejectCall(true)
            .setSkipCallLog(false)
            .setSkipNotification(false)
            .build()
    }
}
