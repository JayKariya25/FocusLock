package dev.focuslock.android.lock

import dev.focuslock.android.data.api.StatusOut
import java.time.Instant

/** What the phone should be doing right now. */
sealed interface LockDecision {
    /** Not paired (or revoked): FocusLock enforces nothing. */
    data object Off : LockDecision

    /** Paired, and the backend says the phone may be used. */
    data object Unlocked : LockDecision

    /** Paired, and the phone must stay in Lock Task Mode. */
    data object Locked : LockDecision

    /** Would be locked, but the backend has been unreachable for too long (spec 4.5). */
    data object Failsafe : LockDecision
}

object LockPolicy {
    /**
     * Would the backend answer "locked" right now? Usually that's just the last status, but
     * two changes are predicted locally so going offline can't dodge them:
     * - an emergency window ends at `unlocked_until`;
     * - a day with a start time set on the dashboard starts at `scheduled_start_at` (same rule
     *   as the backend). Without one the day waits for Start Day: there is no auto-start.
     */
    fun expectLocked(status: StatusOut?, serverNow: Instant): Boolean {
        status ?: return false
        val lock = status.lock
        if (lock.locked) return true
        return when (lock.reason) {
            "EMERGENCY_UNLOCK" -> lock.unlockedUntil?.let { !serverNow.isBefore(it) } ?: false
            "NOT_STARTED" -> {
                val start = status.day.scheduledStartAt
                status.day.status == "PENDING" && start != null &&
                    !serverNow.isBefore(start) && serverNow.isBefore(status.day.endsAt)
            }
            else -> false
        }
    }

    fun decide(paired: Boolean, status: StatusOut?, serverNow: Instant, failsafeActive: Boolean): LockDecision =
        when {
            !paired -> LockDecision.Off
            !expectLocked(status, serverNow) -> LockDecision.Unlocked
            failsafeActive -> LockDecision.Failsafe
            else -> LockDecision.Locked
        }
}
