package dev.focuslock.android

import android.content.Context
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import dev.focuslock.android.data.FocusLockRepository
import dev.focuslock.android.data.api.ApiClient
import dev.focuslock.android.data.api.ApiException
import dev.focuslock.android.data.local.AppDatabase
import dev.focuslock.android.data.local.DeviceStore
import dev.focuslock.android.data.local.Pairing
import dev.focuslock.android.lock.LockState
import dev.focuslock.android.ui.MainViewModel
import dev.focuslock.android.ui.ReportUi
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.setMain
import kotlinx.coroutines.withTimeout
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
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
import java.util.concurrent.TimeUnit

/** Phase 7: the report is fetched on demand, never cached, and doesn't touch the lock. */
@OptIn(ExperimentalCoroutinesApi::class)
@RunWith(AndroidJUnit4::class)
class ReportTest {
    @get:Rule val tmp = TemporaryFolder()

    private val server = MockWebServer()
    private val storeScope = CoroutineScope(Dispatchers.IO + SupervisorJob())
    private lateinit var db: AppDatabase
    private lateinit var store: DeviceStore
    private lateinit var repo: FocusLockRepository

    @Before fun setUp() {
        Dispatchers.setMain(Dispatchers.Unconfined)
        server.start()
        val ctx = ApplicationProvider.getApplicationContext<Context>()
        db = Room.inMemoryDatabaseBuilder(ctx, AppDatabase::class.java).allowMainThreadQueries().build()
        store = DeviceStore(
            PreferenceDataStoreFactory.create(scope = storeScope) { tmp.newFile("device.preferences_pb") },
            FakeCipher(),
        )
        repo = FocusLockRepository(store, db, ApiClient::create) { T0 }
        runBlocking { store.save(Pairing(server.url("/").toString(), 7, "Pixel 8", "device.jwt.token")) }
    }

    @After fun tearDown() {
        db.close()
        storeScope.cancel()
        runCatching { server.close() }
        Dispatchers.resetMain()
    }

    private fun ok(body: String) = MockResponse.Builder().code(200).body(body)
        .addHeader("Content-Type", "application/json").build()

    private fun take() = server.takeRequest(1, TimeUnit.SECONDS)!!

    @Test fun asksForTheMonthWithTheDeviceToken() = runBlocking {
        server.enqueue(ok(reportJson()))
        server.enqueue(ok(reportJson(month = "2026-11")))

        val current = repo.report(null)
        assertEquals("2026-12", current.month)
        assertEquals(3, current.days.size)
        assertFalse(current.days.last().finished)
        assertEquals("Landlord called about a water leak", current.emergencyUnlocks.events.single().reason)
        val first = take()
        assertEquals("/api/v1/reports/monthly", first.target)
        assertEquals("Bearer device.jwt.token", first.headers["Authorization"])

        repo.report("2026-11")
        assertEquals("/api/v1/reports/monthly?month=2026-11", take().target)
        // Nothing about the report is stored, and the lock's sync state is untouched.
        assertNull(db.syncState().get())
    }

    @Test fun offlineIsAnError() = runBlocking {
        server.close()
        try {
            repo.report(null)
            fail("expected Unavailable")
        } catch (e: ApiException.Unavailable) {
            // expected
        }
    }

    @Test fun viewModelOpensSwitchesMonthsAndCloses() = runBlocking {
        val vm = MainViewModel(repo, MutableStateFlow(LockState()), {}, allowCleartext = true)
        server.enqueue(ok(reportJson()))
        vm.openReport()
        var ui = settled(vm) { it.data?.month == "2026-12" }
        assertTrue(ui.open)
        assertEquals("2026-12", ui.data?.month)

        server.enqueue(ok(reportJson(month = "2026-11", empty = true)))
        vm.showReportMonth("2026-11")
        ui = settled(vm) { it.data?.month == "2026-11" }
        assertEquals("2026-11", ui.month)
        assertTrue(ui.data!!.days.isEmpty())

        server.enqueue(MockResponse.Builder().code(503).body("down").build())
        vm.showReportMonth("2026-12")
        ui = settled(vm) { it.error != null }
        assertEquals("Can't reach the server. The report needs an internet connection.", ui.error)
        assertEquals("2026-11", ui.data?.month) // the last month stays on screen

        server.enqueue(ok(reportJson()))
        vm.retryReport()
        ui = settled(vm) { it.error == null && it.data?.month == "2026-12" }
        assertNull(ui.error)
        assertEquals("2026-12", ui.data?.month)
        assertEquals(
            listOf("/api/v1/reports/monthly", "/api/v1/reports/monthly?month=2026-11",
                "/api/v1/reports/monthly?month=2026-12", "/api/v1/reports/monthly?month=2026-12"),
            List(4) { take().target },
        )

        vm.closeReport()
        assertEquals(ReportUi(), vm.state.first { !it.report.open }.report)
    }

    /**
     * Waits for the report to finish loading *with the expected outcome*. `vm.state` combines
     * flows that emit on background threads, so right after an action it can still show the
     * previous result, which is also "open and not loading". Waiting for any settled state made
     * this test flaky on slow CI runners.
     */
    private suspend fun settled(vm: MainViewModel, outcome: (ReportUi) -> Boolean): ReportUi =
        withTimeout(5_000) {
            vm.state.first { it.report.open && !it.report.loading && outcome(it.report) }.report
        }
}
