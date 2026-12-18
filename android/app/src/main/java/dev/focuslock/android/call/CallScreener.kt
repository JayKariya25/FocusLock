package dev.focuslock.android.call

import android.util.Log
import dev.focuslock.android.data.FocusLockRepository
import dev.focuslock.android.data.api.CallIn
import dev.focuslock.android.data.local.RecentCallDao
import dev.focuslock.android.data.local.RecentCallEntity
import kotlinx.coroutines.flow.first
import java.time.Duration
import java.time.Instant
import java.util.UUID

/**
 * The call rules of spec 4.7, used by [FocusLockScreeningService] (incoming) and
 * [FocusLockRedirectionService] (outgoing). Nothing is filtered or logged unless the phone is
 * actually locked (paired, Device Owner, and the lock decision is Locked).
 *
 * While locked:
 * - Emergency numbers always go through, both ways.
 * - Outgoing: only emergency contacts.
 * - Incoming from a stranger: silenced and shown as missed.
 * - Incoming from a contact: silenced, unless it's their Nth call (repeat_call_threshold,
 *   2 or 3) within repeat_call_window_seconds. All N calls have to fall inside one window.
 *
 * Every decision is queued for the backend. Strangers' numbers are never queued: only
 * contacts' numbers are (Jay's privacy choice for Phase 6).
 */
/** [ring]: let the call ring. [locked]: the phone was locked, so nothing else would show it. */
data class IncomingDecision(val ring: Boolean, val locked: Boolean)

class CallScreener(
    private val repo: FocusLockRepository,
    private val recent: RecentCallDao,
    /** True when the phone is locked right now. */
    private val isLocked: suspend () -> Boolean,
    private val isEmergencyNumber: (String) -> Boolean,
    private val now: () -> Instant = Instant::now,
    /** Called after an event was queued (sends it soon). */
    private val onLogged: () -> Unit = {},
) {
    suspend fun screenIncoming(number: String?, emergencyCallback: Boolean = false): IncomingDecision {
        if (!isLocked()) return IncomingDecision(ring = true, locked = false)
        if (emergencyCallback || (number != null && isEmergencyNumber(number))) {
            log(INCOMING, EMERGENCY_SERVICE, null)
            return IncomingDecision(ring = true, locked = true)
        }
        val contact = PhoneNumbers.findContact(number, repo.contacts())
        if (contact == null) {
            log(INCOMING, REJECTED, null)
            return IncomingDecision(ring = false, locked = true)
        }
        val (window, threshold) = repeatRule()
        val nowMs = now().toEpochMilli()
        recent.prune(nowMs - KEEP.toMillis())
        val earlier = recent.countSince(contact.phoneE164, nowMs - window.toMillis())
        recent.insert(RecentCallEntity(number = contact.phoneE164, atMs = nowMs))
        val ring = earlier + 1 >= threshold
        Log.i(TAG, "Contact ${contact.id} call #${earlier + 1} in window: ${if (ring) "ring" else "silence"}")
        log(INCOMING, if (ring) RANG_THROUGH else REJECTED, contact.phoneE164)
        return IncomingDecision(ring, locked = true)
    }

    /** True to let the call be placed. */
    suspend fun checkOutgoing(number: String?): Boolean {
        if (!isLocked()) return true
        // Logged by noteOutgoing(): Android doesn't normally send emergency calls here at all.
        if (number != null && isEmergencyNumber(number)) return true
        val contact = PhoneNumbers.findContact(number, repo.contacts())
        log(OUTGOING, if (contact != null) RANG_THROUGH else REJECTED, contact?.phoneE164)
        return contact != null
    }

    /**
     * Every outgoing call, as reported to the screening service (which can't block it). Only
     * used to log emergency calls made during a lock, which never reach [checkOutgoing].
     */
    suspend fun noteOutgoing(number: String?) {
        if (number != null && isEmergencyNumber(number) && isLocked()) log(OUTGOING, EMERGENCY_SERVICE, null)
    }

    private suspend fun repeatRule(): Pair<Duration, Int> {
        val values = repo.snapshot.first().settings?.values
        return Duration.ofSeconds((values?.repeatCallWindowSeconds ?: DEFAULT_WINDOW_S).toLong()) to
            (values?.repeatCallThreshold ?: DEFAULT_THRESHOLD)
    }

    private suspend fun log(direction: String, outcome: String, number: String?) {
        // The server's clock, so a wrong phone clock can't put the call on the wrong day.
        val at = repo.snapshot.first().clock.now(now())
        repo.enqueueCall(CallIn(UUID.randomUUID().toString(), at, direction, outcome, number))
        onLogged()
    }

    companion object {
        private const val TAG = "FocusLockCalls"
        const val INCOMING = "INCOMING"
        const val OUTGOING = "OUTGOING"
        const val REJECTED = "REJECTED"
        const val RANG_THROUGH = "RANG_THROUGH"
        const val EMERGENCY_SERVICE = "EMERGENCY_SERVICE"
        private const val DEFAULT_WINDOW_S = 180
        private const val DEFAULT_THRESHOLD = 2
        /** Longer than the longest allowed window (15 min). */
        private val KEEP: Duration = Duration.ofHours(1)
    }
}
