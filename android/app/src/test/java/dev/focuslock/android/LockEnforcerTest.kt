package dev.focuslock.android

import android.content.Context
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import dev.focuslock.android.data.FocusLockRepository
import dev.focuslock.android.data.api.ApiJson
import dev.focuslock.android.data.api.FailsafeIn
import dev.focuslock.android.data.local.AppDatabase
import dev.focuslock.android.data.local.DeviceStore
import dev.focuslock.android.data.local.Pairing
import dev.focuslock.android.lock.DeviceController
import dev.focuslock.android.lock.LockDecision
import dev.focuslock.android.lock.LockEnforcer
import dev.focuslock.android.lock.LockStore
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import java.time.Duration
import java.time.Instant

class FakeController(var owner: Boolean = true) : DeviceController {
    val calls = mutableListOf<String>()
    var inLockTask = false
    override val isDeviceOwner get() = owner
    override fun applyLocked(paymentPackage: String?) { calls += "locked:$paymentPackage" }
    override fun applyUnlocked() { calls += "unlocked"; inLockTask = false }
    override fun releaseDeviceOwner() { calls += "release"; owner = false }
    var homeReleased = 0
    override fun releaseHome() { homeReleased++ }
    /** Every setDefaultAppsLocked call, in order. */
    val defaultApps = mutableListOf<Boolean>()
    override fun setDefaultAppsLocked(locked: Boolean) { defaultApps += locked }
    override fun isInLockTask() = inLockTask
    override fun showLockScreen() { calls += "show"; inLockTask = true }
}

@RunWith(AndroidJUnit4::class)
class LockEnforcerTest {
    @get:Rule val tmp = TemporaryFolder()

    private val scope = CoroutineScope(Dispatchers.IO + SupervisorJob())
    private lateinit var db: AppDatabase
    private lateinit var deviceStore: DeviceStore
    private lateinit var enforcer: LockEnforcer
    private val controller = FakeController()
    private var wall: Instant = T0
    private var elapsedMs = 0L
    private var boot = 1
    private var active: Boolean? = null
    private var roles = false

    @Before fun setUp() {
        val ctx = ApplicationProvider.getApplicationContext<Context>()
        db = Room.inMemoryDatabaseBuilder(ctx, AppDatabase::class.java).allowMainThreadQueries().build()
        deviceStore = DeviceStore(
            PreferenceDataStoreFactory.create(scope = scope) { tmp.newFile("device.preferences_pb") },
            FakeCipher(),
        )
        val repo = FocusLockRepository(deviceStore, db) { wall }
        enforcer = LockEnforcer(
            repo, controller,
            LockStore(PreferenceDataStoreFactory.create(scope = scope) { tmp.newFile("lock.preferences_pb") }),
            scope, elapsed = { elapsedMs }, bootCount = { boot }, now = { wall },
            onActive = { active = it },
            callRolesHeld = { roles },
        )
    }

    @After fun tearDown() {
        db.close()
        scope.cancel()
    }

    private fun minutes(m: Long) = Duration.ofMinutes(m)

    private fun paired() = runBlocking {
        deviceStore.save(Pairing("http://localhost:8000/", 7, "Pixel 8", "jwt"))
    }

    /** The backend answered (this is what a successful refresh() records). */
    private fun contact(json: String = statusJson(locked = true), payment: String? = null) = runBlocking {
        db.syncState().recordStatus(json, wall.toEpochMilli(), 0)
        val settings = settingsJson().replace("\"payment_app_package\": null",
            "\"payment_app_package\": ${payment?.let { "\"$it\"" } ?: "null"}")
        db.syncState().recordSettings(settings, 3)
    }

    private fun failed() = runBlocking { db.syncState().recordFailure(wall.toEpochMilli(), "timeout") }

    private fun enforce() = runBlocking { enforcer.enforce() }

    private fun queuedFailsafes() = runBlocking {
        db.outbox().peek(10).map { ApiJson.decodeFromString<FailsafeIn>(it.payloadJson) }
    }

    @Test fun lockedStatusLocksAndShowsTheLockScreenOnce() {
        paired(); contact(payment = "com.example.upi")
        assertEquals(LockDecision.Locked, enforce())
        assertEquals(LockDecision.Locked, enforce())
        assertEquals(listOf("locked:com.example.upi", "show"), controller.calls)
        assertEquals(true, active)
        assertTrue(enforcer.state.value.deviceOwner)
    }

    @Test fun lockScreenIsShownAgainIfSomethingLeftLockTask() {
        paired(); contact()
        enforce()
        controller.inLockTask = false
        elapsedMs += 10_000
        enforce()
        assertEquals(listOf("locked:null", "show", "show"), controller.calls)
    }

    @Test fun unlockedStatusClearsThePolicies() {
        paired(); contact()
        enforce()
        contact(statusJson(locked = false, reason = "TARGET_MET", dayStatus = "MET"))
        assertEquals(LockDecision.Unlocked, enforce())
        assertEquals("unlocked", controller.calls.last())
    }

    @Test fun withoutDeviceOwnerNothingIsTouched() {
        controller.owner = false
        paired(); contact()
        elapsedMs = minutes(500).toMillis()
        assertEquals(LockDecision.Locked, enforce())
        elapsedMs = minutes(1000).toMillis()
        enforce()
        assertTrue(controller.calls.isEmpty())
        assertEquals(2, controller.homeReleased)
        assertEquals(false, active)
        assertTrue("no failsafe events when nothing was locked", queuedFailsafes().isEmpty())
    }

    @Test fun emergencyWindowRelocksOfflineAtItsEnd() {
        paired()
        contact(statusJson(locked = false, reason = "EMERGENCY_UNLOCK", unlockedUntil = "2026-12-15T06:30:00Z"))
        assertEquals(LockDecision.Unlocked, enforce())
        wall = T0 + minutes(31); elapsedMs = minutes(31).toMillis(); failed()
        assertEquals(LockDecision.Locked, enforce())
    }

    @Test fun failsafeUnlocksAfterThreeHoursAndEndsOnContact() {
        paired(); contact()
        enforce()
        wall = T0 + minutes(179); elapsedMs = minutes(179).toMillis(); failed()
        assertEquals(LockDecision.Locked, enforce())

        wall = T0 + minutes(180); elapsedMs = minutes(180).toMillis(); failed()
        assertEquals(LockDecision.Failsafe, enforce())
        assertEquals("unlocked", controller.calls.last())
        val started = queuedFailsafes().single()
        assertEquals(T0 + minutes(180), started.startedAt)
        assertNull(started.endedAt)

        // Still offline: stays unlocked, no second event.
        elapsedMs += minutes(60).toMillis()
        assertEquals(LockDecision.Failsafe, enforce())

        // The backend answers again: the same event gets its end, and the phone relocks.
        wall = T0 + minutes(250); contact()
        assertEquals(LockDecision.Locked, enforce())
        val ended = queuedFailsafes().single()
        assertEquals(started.clientEventId, ended.clientEventId)
        assertEquals(T0 + minutes(250), ended.endedAt)
    }

    @Test fun failsafeOnlyWhenTheBackendWouldLock() {
        paired(); contact(statusJson(locked = false, reason = "TARGET_MET", dayStatus = "MET"))
        enforce()
        elapsedMs = minutes(400).toMillis(); failed()
        assertEquals(LockDecision.Unlocked, enforce())
        assertTrue(queuedFailsafes().isEmpty())
    }

    @Test fun changingTheClockDoesNotTriggerTheFailsafe() {
        paired(); contact()
        enforce()
        wall = T0 + minutes(600); elapsedMs = minutes(5).toMillis(); failed()
        assertEquals(LockDecision.Locked, enforce())
    }

    @Test fun offlineTimeSurvivesAReboot() {
        paired(); contact()
        enforce()
        elapsedMs = minutes(120).toMillis(); failed()
        assertEquals(LockDecision.Locked, enforce())
        boot = 2; elapsedMs = minutes(59).toMillis()
        assertEquals(LockDecision.Locked, enforce())
        elapsedMs = minutes(60).toMillis()
        assertEquals(LockDecision.Failsafe, enforce())
    }

    @Test fun revokedUnlocksAndStopsTheService() {
        paired(); contact()
        enforce()
        runBlocking { deviceStore.markRevoked() }
        assertEquals(LockDecision.Off, enforce())
        assertEquals("unlocked", controller.calls.last())
        assertEquals(false, active)
    }

    @Test fun debugOfflineTimeTriggersTheFailsafe() {
        paired(); contact()
        enforce()
        failed()
        runBlocking { enforcer.addOfflineTime(180) }
        assertEquals(LockDecision.Failsafe, enforcer.state.value.decision)
    }

    @Test fun defaultAppsAreBlockedOnceTheCallRolesAreHeld() {
        paired(); contact()
        enforce()
        assertEquals(listOf(false), controller.defaultApps) // roles not granted yet: prompt must work
        assertFalse(enforcer.state.value.callFiltering)

        roles = true
        enforce()
        assertTrue(enforcer.state.value.callFiltering)
        // Stays on when the phone unlocks: it protects the roles between locks.
        contact(statusJson(locked = false, reason = "TARGET_MET", dayStatus = "MET"))
        enforce()
        assertEquals(listOf(false, true), controller.defaultApps)

        // Revoked: nothing to protect any more.
        runBlocking { deviceStore.markRevoked() }
        enforce()
        assertEquals(listOf(false, true, false), controller.defaultApps)
    }

    @Test fun defaultAppsAreLeftAloneWithoutDeviceOwner() {
        controller.owner = false
        roles = true
        paired(); contact()
        enforce()
        assertTrue(controller.defaultApps.isEmpty())
    }

    @Test fun releaseDeviceOwnerStopsEnforcing() {
        paired(); contact()
        enforce()
        enforcer.releaseDeviceOwner()
        assertFalse(controller.owner)
        assertEquals(LockDecision.Locked, enforce())  // still computed for the screen
        assertEquals(listOf("locked:null", "show", "release"), controller.calls)
        assertEquals(false, active)
    }
}
