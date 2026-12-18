package dev.focuslock.android

import android.app.Application
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.work.ListenableWorker
import androidx.work.testing.TestListenableWorkerBuilder
import dev.focuslock.android.data.FocusLockRepository
import dev.focuslock.android.data.local.AppDatabase
import dev.focuslock.android.data.local.DeviceStore
import dev.focuslock.android.data.local.Pairing
import dev.focuslock.android.sync.RepositoryOwner
import dev.focuslock.android.sync.SyncWorker
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import java.util.UUID

class TestApp : Application(), RepositoryOwner {
    override lateinit var repository: FocusLockRepository
}

@RunWith(AndroidJUnit4::class)
@Config(application = TestApp::class)
class SyncWorkerTest {
    @get:Rule val tmp = TemporaryFolder()
    private val server = MockWebServer()
    private val scope = CoroutineScope(Dispatchers.IO + SupervisorJob())
    private lateinit var app: TestApp
    private lateinit var db: AppDatabase

    @Before fun setUp() {
        server.start()
        app = ApplicationProvider.getApplicationContext()
        db = Room.inMemoryDatabaseBuilder(app, AppDatabase::class.java).allowMainThreadQueries().build()
        val store = DeviceStore(
            PreferenceDataStoreFactory.create(scope = scope) { tmp.newFile("device.preferences_pb") },
            FakeCipher(),
        )
        runBlocking { store.save(Pairing(server.url("/").toString(), 7, "Pixel 8", "tok")) }
        app.repository = FocusLockRepository(store, db)
    }

    @After fun tearDown() {
        db.close()
        scope.cancel()
        server.close()
    }

    private fun json(code: Int, body: String) =
        MockResponse.Builder().code(code).body(body).addHeader("Content-Type", "application/json").build()

    private fun runWorker(attempt: Int = 0) = runBlocking {
        TestListenableWorkerBuilder<SyncWorker>(app).setRunAttemptCount(attempt).build().doWork()
    }

    @Test fun refreshesStatusAndDrainsTheQueueInTheBackground() {
        runBlocking { app.repository.enqueueFailsafe(UUID.randomUUID(), T0, T0.plusSeconds(60)) }
        server.enqueue(json(200, statusJson()))
        server.enqueue(json(200, contactsJson()))
        server.enqueue(json(200, settingsJson()))
        server.enqueue(json(200, """{"failsafe_upserted": 1, "calls_inserted": 0, "calls_duplicate": 0}"""))

        assertEquals(ListenableWorker.Result.success(), runWorker())
        assertEquals(4, server.requestCount)
        runBlocking {
            assertEquals(0, app.repository.pendingEvents.first())
            assertTrue(app.repository.snapshot.first().status!!.lock.locked)
        }
    }

    @Test fun retriesWhileTheServerIsDownThenGivesUpUntilTheNextPeriod() {
        server.close()
        assertEquals(ListenableWorker.Result.retry(), runWorker(attempt = 0))
        assertEquals(ListenableWorker.Result.success(), runWorker(attempt = 3))
    }

    @Test fun revokedIsNotRetried() {
        server.enqueue(json(401, errorJson("device_revoked", "unpaired")))
        assertEquals(ListenableWorker.Result.success(), runWorker())
    }
}
