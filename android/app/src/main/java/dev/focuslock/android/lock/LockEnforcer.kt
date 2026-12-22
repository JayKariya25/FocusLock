package dev.focuslock.android.lock

import android.util.Log
import dev.focuslock.android.data.FocusLockRepository
import dev.focuslock.android.data.SyncSnapshot
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.time.Duration
import java.time.Instant
import java.util.UUID

data class LockState(
    val decision: LockDecision = LockDecision.Off,
    val deviceOwner: Boolean = false,
    /** Phone-on time without backend contact, for the failsafe. */
    val offlineMs: Long = 0,
    /** FocusLock holds both call roles (screening + redirection), so calls are filtered. */
    val callFiltering: Boolean = false,
)

/**
 * Turns "what the backend said" + "how long we've been offline" into a [LockDecision] and
 * applies it through [DeviceController]. Runs on every status/pairing change, on the
 * background service's ticks, and exactly when an emergency window ends.
 */
class LockEnforcer(
    private val repo: FocusLockRepository,
    private val controller: DeviceController,
    private val store: LockStore,
    private val scope: CoroutineScope,
    private val elapsed: () -> Long,
    private val bootCount: () -> Int,
    private val now: () -> Instant = Instant::now,
    /** Called with true while there is something to enforce (paired + Device Owner). */
    private val onActive: (Boolean) -> Unit = {},
    /** Whether FocusLock holds the call-screening and call-redirection roles. */
    private val callRolesHeld: () -> Boolean = { false },
) {
    private val mutex = Mutex()
    private val _state = MutableStateFlow(LockState())
    val state: StateFlow<LockState> = _state.asStateFlow()

    private var applied: String? = null
    private var defaultAppsLocked: Boolean? = null
    private var lastShownAt = Long.MIN_VALUE
    private var timer: Job? = null

    /** Re-evaluates whenever the pairing or the cached status changes. */
    fun start() {
        scope.launch { combine(repo.device, repo.snapshot) { _, _ -> }.collect { enforce() } }
    }

    fun requestEnforce() {
        scope.launch { enforce() }
    }

    suspend fun enforce(): LockDecision = mutex.withLock {
        val device = repo.device.first()
        val snap = repo.snapshot.first()
        val paired = device.pairing != null
        val owner = controller.isDeviceOwner
        val serverNow = snap.clock.now(now())
        val contactMs = snap.lastContactAt?.toEpochMilli()
        val enforcing = paired && owner

        val before = store.load()
        var fs = if (enforcing) {
            FailsafeMeter.tick(before, elapsed(), bootCount(), contactMs)
        } else {
            FailsafeState(lastContactSeen = contactMs, eventId = before.eventId, startedAt = before.startedAt)
        }
        val contacted = contactMs != null && contactMs != before.lastContactSeen

        // A running failsafe ends as soon as the backend answers (or there's nothing to enforce).
        if (fs.active && (contacted || !enforcing)) {
            repo.enqueueFailsafe(UUID.fromString(fs.eventId), Instant.ofEpochMilli(fs.startedAt ?: 0), serverNow)
            Log.i(TAG, "Failsafe ended")
            fs = fs.copy(eventId = null, startedAt = null)
        }
        val threshold = failsafeMillis(snap)
        if (enforcing && !fs.active && fs.offlineMs >= threshold && LockPolicy.expectLocked(snap.status, serverNow)) {
            val id = UUID.randomUUID()
            repo.enqueueFailsafe(id, serverNow, null)
            Log.i(TAG, "Failsafe unlock after ${fs.offlineMs / 60_000} min without contact")
            fs = fs.copy(eventId = id.toString(), startedAt = serverNow.toEpochMilli())
        }
        store.save(fs)

        val decision = LockPolicy.decide(paired, snap.status, serverNow, fs.active)
        val roles = callRolesHeld()
        if (owner) {
            apply(decision, snap)
            // Keep the call roles once granted. Not before: Android's role prompt needs it off.
            val guard = enforcing && roles
            if (guard != defaultAppsLocked) {
                controller.setDefaultAppsLocked(guard)
                defaultAppsLocked = guard
            }
        } else {
            applied = null               // e.g. after the kill switch
            defaultAppsLocked = null
            controller.releaseHome()     // e.g. after `dpm remove-active-admin`
        }
        _state.value = LockState(decision, owner, fs.offlineMs, roles)
        scheduleNextChange(snap, serverNow)
        onActive(enforcing)
        decision
    }

    /** Debug builds: pretend the phone has been offline for longer (to test the failsafe). */
    suspend fun addOfflineTime(minutes: Int) {
        mutex.withLock { store.save(store.load().let { it.copy(offlineMs = it.offlineMs + minutes * 60_000L) }) }
        enforce()
    }

    /** The "Remove Device Owner" button. Only offered while nothing is being enforced. */
    fun releaseDeviceOwner() {
        controller.releaseDeviceOwner()
        applied = null
        defaultAppsLocked = null
        requestEnforce()
    }

    private fun apply(decision: LockDecision, snap: SyncSnapshot) {
        val payment = snap.settings?.values?.paymentAppPackage
        val key = if (decision == LockDecision.Locked) "locked:$payment" else "unlocked"
        if (key != applied) {
            if (decision == LockDecision.Locked) controller.applyLocked(payment) else controller.applyUnlocked()
            Log.i(TAG, "Applied $key ($decision)")
            applied = key
        }
        if (decision == LockDecision.Locked && !controller.isInLockTask()) {
            val t = elapsed()
            if (lastShownAt == Long.MIN_VALUE || t - lastShownAt >= SHOW_THROTTLE_MS) {
                lastShownAt = t
                controller.showLockScreen()
            }
        }
    }

    /** Wakes up exactly when an emergency window ends or a scheduled start is due. */
    private fun scheduleNextChange(snap: SyncSnapshot, serverNow: Instant) {
        timer?.cancel()
        val status = snap.status ?: return
        val at = when (status.lock.reason) {
            "EMERGENCY_UNLOCK" -> status.lock.unlockedUntil
            "NOT_STARTED" -> status.day.scheduledStartAt.takeIf { status.day.status == "PENDING" }
            else -> null
        } ?: return
        if (!at.isAfter(serverNow)) return
        val wait = Duration.between(serverNow, at).toMillis() + 500
        // requestEnforce() starts a separate coroutine, so the enforce() it runs can cancel and
        // replace this timer without cancelling itself.
        timer = scope.launch {
            delay(wait)
            requestEnforce()
        }
    }

    private fun failsafeMillis(snap: SyncSnapshot): Long =
        (snap.settings?.values?.failsafeMinutes ?: DEFAULT_FAILSAFE_MINUTES) * 60_000L

    companion object {
        private const val TAG = "FocusLockLock"
        const val DEFAULT_FAILSAFE_MINUTES = 180
        private const val SHOW_THROTTLE_MS = 5_000L
    }
}
