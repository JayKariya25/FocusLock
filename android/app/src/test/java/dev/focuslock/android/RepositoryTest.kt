package dev.focuslock.android

import android.content.Context
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import dev.focuslock.android.data.FocusLockRepository
import dev.focuslock.android.data.RefreshOutcome
import dev.focuslock.android.data.api.ApiClient
import dev.focuslock.android.data.api.ApiException
import dev.focuslock.android.data.api.CallIn
import dev.focuslock.android.data.local.AppDatabase
import dev.focuslock.android.data.local.DeviceStore
import dev.focuslock.android.data.local.Pairing
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.RecordedRequest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import java.time.Instant
import java.util.UUID
import java.util.concurrent.TimeUnit

@RunWith(AndroidJUnit4::class)
class RepositoryTest {
    @get:Rule val tmp = TemporaryFolder()

    private val server = MockWebServer()
    private val storeScope = CoroutineScope(Dispatchers.IO + SupervisorJob())
    private lateinit var db: AppDatabase
    private lateinit var store: DeviceStore
    private lateinit var repo: FocusLockRepository
    private var clockNow: Instant = T0

    @Before fun setUp() {
        server.start()
        val ctx = ApplicationProvider.getApplicationContext<Context>()
        db = Room.inMemoryDatabaseBuilder(ctx, AppDatabase::class.java).allowMainThreadQueries().build()
        store = DeviceStore(
            PreferenceDataStoreFactory.create(scope = storeScope) { tmp.newFile("device.preferences_pb") },
            FakeCipher(),
        )
        repo = FocusLockRepository(store, db, ApiClient::create) { clockNow }
    }

    @After fun tearDown() {
        db.close()
        storeScope.cancel()
        runCatching { server.close() }
    }

    private fun ok(body: String) = MockResponse.Builder().code(200).body(body)
        .addHeader("Content-Type", "application/json").build()

    private fun status(code: Int, body: String) = MockResponse.Builder().code(code).body(body)
        .addHeader("Content-Type", "application/json").build()

    private fun take(): RecordedRequest = server.takeRequest(1, TimeUnit.SECONDS)!!

    private fun paired() = runBlocking {
        store.save(Pairing(server.url("/").toString(), 7, "Pixel 8", "device.jwt.token"))
    }

    // --- pairing ------------------------------------------------------------------------------

    @Test fun pairStoresTheTokenEncrypted() = runBlocking {
        server.enqueue(ok(claimJson()))
        repo.pair(server.url("/"), "ABCDEFGH", "  Pixel 8 ")

        val req = take()
        assertEquals("/api/v1/pairing/claim", req.target)
        assertNull(req.headers["Authorization"])
        assertEquals("""{"code":"ABCDEFGH","device_name":"Pixel 8"}""", req.body?.utf8())
        val pairing = store.current()!!
        assertEquals("device.jwt.token", pairing.token)
        assertEquals(7, pairing.deviceId)
        assertFalse(store.state.first().revoked)
    }

    @Test fun refusesAMacPairingCode() = runBlocking {
        server.enqueue(ok(claimJson(kind = "MAC_AGENT")))
        try {
            repo.pair(server.url("/"), "ABCDEFGH", "Pixel 8")
            fail("expected rejection")
        } catch (e: ApiException.Rejected) {
            assertEquals("wrong_device_kind", e.code)
        }
        assertNull(store.current())
    }

    @Test fun invalidPairingCode() = runBlocking {
        server.enqueue(status(400, errorJson("invalid_pairing_code", "Pairing code is invalid or expired.")))
        try {
            repo.pair(server.url("/"), "ABCDEFGH", "Pixel 8")
            fail("expected rejection")
        } catch (e: ApiException.Rejected) {
            assertEquals("invalid_pairing_code", e.code)
        }
    }

    // --- refresh ------------------------------------------------------------------------------

    @Test fun refreshCachesStatusAndFetchesSettingsOnlyWhenTheVersionChanges() = runBlocking {
        paired()
        server.enqueue(ok(statusJson(configVersion = 3)))
        server.enqueue(ok(contactsJson()))
        server.enqueue(ok(settingsJson(version = 3)))
        assertEquals(RefreshOutcome.Ok, repo.refresh())

        val first = take()
        assertEquals("/api/v1/state", first.target)
        assertEquals("Bearer device.jwt.token", first.headers["Authorization"])
        assertEquals("/api/v1/contacts", take().target)
        assertEquals("/api/v1/settings", take().target)

        val snap = repo.snapshot.first()
        assertTrue(snap.status!!.lock.locked)
        assertEquals("Asia/Kolkata", snap.settings!!.values.timezone)
        assertEquals(listOf("Mom"), snap.contacts!!.map { it.name })
        assertEquals("+919812345678", repo.contacts().single().phoneE164)
        assertEquals(T0, snap.lastContactAt)
        assertFalse(snap.offline)

        // Same config_version → no second /settings or /contacts call.
        server.enqueue(ok(statusJson(configVersion = 3)))
        repo.refresh()
        assertEquals("/api/v1/state", take().target)
        assertEquals(4, server.requestCount)

        // Dashboard changed a setting → refetch.
        server.enqueue(ok(statusJson(configVersion = 4)))
        server.enqueue(ok(contactsJson()))
        server.enqueue(ok(settingsJson(version = 4, timezone = "UTC")))
        repo.refresh()
        assertEquals("UTC", repo.snapshot.first().settings!!.values.timezone)
    }

    @Test fun measuresTheServerClockOffset() = runBlocking {
        paired()
        clockNow = Instant.parse("2026-12-15T05:58:00Z") // phone is 2 min behind
        server.enqueue(ok(statusJson(serverTime = "2026-12-15T06:00:00Z")))
        server.enqueue(ok(contactsJson()))
        server.enqueue(ok(settingsJson()))
        repo.refresh()
        assertEquals(120_000L, repo.snapshot.first().clock.offsetMillis)
    }

    @Test fun offlineKeepsTheLastStatusAndFlagsIt() = runBlocking {
        paired()
        server.enqueue(ok(statusJson(targetDone = 90)))
        server.enqueue(ok(contactsJson()))
        server.enqueue(ok(settingsJson()))
        repo.refresh()

        server.close()
        clockNow = T0.plusSeconds(600)
        val outcome = repo.refresh()
        assertTrue(outcome is RefreshOutcome.Failed && outcome.error is ApiException.Unavailable)

        val snap = repo.snapshot.first()
        assertTrue(snap.offline)
        assertEquals(90, snap.status!!.progress.target.done)
        assertEquals(T0, snap.lastContactAt)
        assertEquals(T0.plusSeconds(600), snap.lastAttemptAt)
    }

    @Test fun serverErrorCountsAsOffline() = runBlocking {
        paired()
        server.enqueue(status(503, "Service Unavailable"))
        val outcome = repo.refresh()
        assertTrue(outcome is RefreshOutcome.Failed && outcome.error is ApiException.Unavailable)
        assertTrue(repo.snapshot.first().offline)
    }

    @Test fun revokedTokenUnpairsThePhone() = runBlocking {
        paired()
        server.enqueue(ok(statusJson()))
        server.enqueue(ok(contactsJson()))
        server.enqueue(ok(settingsJson()))
        repo.refresh()

        server.enqueue(status(401, errorJson("device_revoked", "This device has been unpaired")))
        assertEquals(RefreshOutcome.Revoked, repo.refresh())

        val device = store.state.first()
        assertTrue(device.revoked)
        assertNull(device.pairing)
        assertEquals("Pixel 8", device.lastDeviceName) // kept to pre-fill the form
        assertNull(repo.snapshot.first().status)
        assertEquals(RefreshOutcome.NotPaired, repo.refresh())
    }

    @Test fun notPairedDoesNothing() = runBlocking {
        assertEquals(RefreshOutcome.NotPaired, repo.refresh())
        assertEquals(0, server.requestCount)
    }

    // --- OTP -----------------------------------------------------------------------------------

    @Test fun redeemUpdatesTheCachedStatus() = runBlocking {
        paired()
        server.enqueue(ok(statusJson(locked = false, reason = "EMERGENCY_UNLOCK", unlockedUntil = "2026-12-15T06:30:00Z")))
        val s = repo.redeem("123456")

        val req = take()
        assertEquals("/api/v1/emergency/redeem", req.target)
        assertEquals("""{"code":"123456"}""", req.body?.utf8())
        assertEquals("EMERGENCY_UNLOCK", s.lock.reason)
        assertEquals("EMERGENCY_UNLOCK", repo.snapshot.first().status!!.lock.reason)
    }

    @Test fun wrongCodeReportsAttemptsLeft() = runBlocking {
        paired()
        server.enqueue(status(400, errorJson("invalid_code", "Wrong code.", "\"attempts_left\": 4")))
        try {
            repo.redeem("000000")
            fail("expected rejection")
        } catch (e: ApiException.Rejected) {
            assertEquals(4, e.extraInt("attempts_left"))
        }
        assertFalse(repo.snapshot.first().offline) // a wrong code isn't a connection problem
    }

    // --- offline queue -------------------------------------------------------------------------

    private fun refreshWithEvents(vararg syncResponses: MockResponse): RefreshOutcome = runBlocking {
        server.enqueue(ok(statusJson()))
        server.enqueue(ok(contactsJson()))
        server.enqueue(ok(settingsJson()))
        syncResponses.forEach(server::enqueue)
        repo.refresh().also { take(); take(); take() } // skip /state, /contacts and /settings
    }

    private val synced = """{"failsafe_upserted": 1, "calls_inserted": 1, "calls_duplicate": 0}"""

    @Test fun queuedEventsAreSentAndRemoved() = runBlocking {
        paired()
        val id = UUID.randomUUID()
        repo.enqueueFailsafe(id, T0.minusSeconds(3600), null)
        repo.enqueueCall(CallIn(UUID.randomUUID().toString(), T0, "INCOMING", "REJECTED", "+919876543210"))
        assertEquals(2, repo.pendingEvents.first())

        assertEquals(RefreshOutcome.Ok, refreshWithEvents(ok(synced)))
        val body = take().body!!.utf8()
        assertTrue(body.contains("\"client_event_id\":\"$id\""))
        assertTrue(body.contains("\"outcome\":\"REJECTED\""))
        assertEquals(0, repo.pendingEvents.first())
    }

    @Test fun requeuingAFailsafeReplacesTheUnsentOne() = runBlocking {
        val id = UUID.randomUUID()
        repo.enqueueFailsafe(id, T0, null)
        repo.enqueueFailsafe(id, T0, T0.plusSeconds(1800))
        assertEquals(1, repo.pendingEvents.first())
    }

    @Test fun eventsStayQueuedWhileTheServerIsDown() = runBlocking {
        paired()
        repo.enqueueFailsafe(UUID.randomUUID(), T0, null)
        val outcome = refreshWithEvents(status(503, "down"))
        assertTrue(outcome is RefreshOutcome.Failed)
        assertEquals(1, repo.pendingEvents.first())
        assertEquals(1, db.outbox().peek(10).single().attempts)
    }

    @Test fun aRefusedEventIsDroppedWithoutBlockingTheRest() = runBlocking {
        paired()
        repo.enqueueFailsafe(UUID.randomUUID(), T0, null)
        repo.enqueueFailsafe(UUID.randomUUID(), T0.plusSeconds(99_999), null) // "future" event
        val refused = status(422, errorJson("future_event", "Event timestamp is in the future"))

        // batch refused → retried one by one: first accepted, second refused
        assertEquals(RefreshOutcome.Ok, refreshWithEvents(refused, ok(synced), refused))
        assertEquals(6, server.requestCount) // state, contacts, settings + 3 syncs
        assertEquals(0, repo.pendingEvents.first())
    }

    @Test fun forgetClearsEverything() = runBlocking {
        paired()
        repo.enqueueFailsafe(UUID.randomUUID(), T0, null)
        repo.forget()
        assertNull(store.current())
        assertEquals(0, repo.pendingEvents.first())
    }
}
