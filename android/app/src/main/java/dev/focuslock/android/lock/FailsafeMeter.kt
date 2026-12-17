package dev.focuslock.android.lock

/**
 * How long the phone has been switched on without hearing from the backend.
 *
 * Measured with the uptime clock (`elapsedRealtime`, which keeps counting in deep sleep), so
 * changing the date or time can't speed it up. The total is saved on every tick, so a reboot
 * doesn't reset it. Only time spent switched off is lost, which errs on the strict side.
 */
data class FailsafeState(
    val offlineMs: Long = 0,
    /** `elapsedRealtime` at the last tick, and the boot it belongs to. */
    val lastTickElapsed: Long? = null,
    val bootCount: Int? = null,
    /** `last_contact_at` seen at the last tick: a different value means the backend answered. */
    val lastContactSeen: Long? = null,
    /** Set while a failsafe unlock is running: its event id and start (server clock, ms). */
    val eventId: String? = null,
    val startedAt: Long? = null,
) {
    val active: Boolean get() = eventId != null
}

object FailsafeMeter {
    /**
     * @param bootCount `Settings.Global.BOOT_COUNT`, or -1 if unknown. Then a reboot is
     *   detected by the uptime clock going backwards.
     */
    fun tick(state: FailsafeState, elapsedNow: Long, bootCount: Int, lastContact: Long?): FailsafeState {
        if (lastContact != null && lastContact != state.lastContactSeen) {
            return state.copy(offlineMs = 0, lastTickElapsed = elapsedNow, bootCount = bootCount,
                lastContactSeen = lastContact)
        }
        val last = state.lastTickElapsed
        val sameBoot = last != null && elapsedNow >= last &&
            (bootCount < 0 || state.bootCount == null || state.bootCount == bootCount)
        val delta = when {
            last == null -> 0L                 // first tick ever: start counting from here
            sameBoot -> elapsedNow - last
            else -> elapsedNow                 // rebooted: count the uptime since boot
        }
        return state.copy(offlineMs = state.offlineMs + delta, lastTickElapsed = elapsedNow, bootCount = bootCount)
    }
}
