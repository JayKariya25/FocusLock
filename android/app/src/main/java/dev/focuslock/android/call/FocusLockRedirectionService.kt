package dev.focuslock.android.call

import android.content.Intent
import android.net.Uri
import android.telecom.CallRedirectionService
import android.telecom.PhoneAccountHandle
import android.util.Log
import dev.focuslock.android.FocusLockApp
import dev.focuslock.android.MainActivity
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout

/**
 * Outgoing calls (needs the call-redirection role, see [CallRoles]). Android asks before
 * placing every call except emergency calls, which never come here. While locked, only
 * emergency contacts are allowed; the rules are in [CallScreener].
 *
 * Fails open like [FocusLockScreeningService].
 */
class FocusLockRedirectionService : CallRedirectionService() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    override fun onPlaceCall(
        handle: Uri,
        initialPhoneAccount: PhoneAccountHandle,
        allowInteractiveResponse: Boolean,
    ) {
        val number = handle.schemeSpecificPart
        val screener = (application as FocusLockApp).container.callScreener
        scope.launch {
            val allow = try {
                withTimeout(DEADLINE_MS) {
                    withContext(Dispatchers.IO) { screener.checkOutgoing(number) }
                }
            } catch (e: Exception) {
                Log.w(TAG, "Check failed, placing the call", e)
                true
            }
            if (allow) {
                placeCallUnmodified()
            } else {
                cancelCall()
                showWhy()
            }
        }
    }

    /**
     * Back to the lock screen, which explains why and lists the contacts you can call. (A toast
     * wouldn't show: Android hides toasts from background apps without notification access.)
     */
    private fun showWhy() {
        try {
            startActivity(
                Intent(this, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)
                    .putExtra(MainActivity.EXTRA_CALL_BLOCKED, true),
            )
        } catch (e: RuntimeException) {
            Log.w(TAG, "Couldn't show the lock screen", e)
        }
    }

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }

    private companion object {
        const val TAG = "FocusLockCalls"
        /** Android waits about 5 s for an answer. */
        const val DEADLINE_MS = 3_000L
    }
}
