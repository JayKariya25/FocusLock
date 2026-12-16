package dev.focuslock.android.core

/** Same wording as the web dashboard (web/src/lib/labels.ts). */
object Labels {
    fun lockReason(reason: String): String = when (reason) {
        "STUDY_REQUIRED" -> "Locked — study in progress"
        "CARRIED_DEBT" -> "Locked — yesterday's debt is owed"
        "NOT_STARTED" -> "Unlocked — day not started"
        "TARGET_MET" -> "Unlocked — target met"
        "EMERGENCY_UNLOCK" -> "Unlocked — emergency window"
        else -> reason
    }

    fun dayStatus(status: String): String = when (status) {
        "PENDING" -> "Not started"
        "ACTIVE" -> "Active"
        "MET" -> "Target met"
        "MISSED" -> "Missed"
        else -> status
    }
}
