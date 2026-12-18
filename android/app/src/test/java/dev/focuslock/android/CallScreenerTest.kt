package dev.focuslock.android

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import dev.focuslock.android.call.CallScreener
import dev.focuslock.android.call.IncomingDecision
import dev.focuslock.android.call.PhoneNumbers
import dev.focuslock.android.data.FocusLockRepository
import dev.focuslock.android.data.api.ApiJson
import dev.focuslock.android.data.api.CallIn
import dev.focuslock.android.data.local.AppDatabase
import dev.focuslock.android.data.local.DeviceStore
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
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
import java.io.File
import java.time.Duration
import java.time.Instant

class PhoneNumbersTest {
    private val mom = "+919812345678"

    @Test fun internationalFormsMustMatchExactly() {
        assertTrue(PhoneNumbers.matches("+919812345678", mom))
        assertTrue(PhoneNumbers.matches("+91 98123-45678", mom))
        assertTrue(PhoneNumbers.matches("00919812345678", mom))
        assertFalse(PhoneNumbers.matches("+449812345678", mom))
        assertFalse(PhoneNumbers.matches("+9198123456789", mom))
    }

    @Test fun nationalFormsMatchTheEndOfTheNumber() {
        assertTrue(PhoneNumbers.matches("9812345678", mom))
        assertTrue(PhoneNumbers.matches("098123 45678", mom))
        assertTrue(PhoneNumbers.matches("(0) 98123 45678", mom))
    }

    @Test fun shortOrUnrelatedNumbersNeverMatch() {
        assertFalse(PhoneNumbers.matches("12345678", mom))    // leaves 4 digits: too many
        assertFalse(PhoneNumbers.matches("345678", mom))      // too short
        assertFalse(PhoneNumbers.matches("9812345679", mom))
        assertFalse(PhoneNumbers.matches("", mom))
        assertFalse(PhoneNumbers.matches(null, mom))
        assertFalse(PhoneNumbers.matches("Private", mom))
    }
}

@RunWith(AndroidJUnit4::class)
class CallScreenerTest {
    @get:Rule val tmp = TemporaryFolder()

    private val scope = CoroutineScope(Dispatchers.IO + SupervisorJob())
    private lateinit var db: AppDatabase
    private lateinit var repo: FocusLockRepository
    private lateinit var screener: CallScreener
    private var locked = true
    private var wall: Instant = T0
    private var logged = 0

    private val mom = "+919812345678"

    @Before fun setUp() {
        val ctx = ApplicationProvider.getApplicationContext<Context>()
        db = Room.inMemoryDatabaseBuilder(ctx, AppDatabase::class.java).allowMainThreadQueries().build()
        val store = DeviceStore(
            PreferenceDataStoreFactory.create(scope = scope) { tmp.newFile("device.preferences_pb") },
            FakeCipher(),
        )
        repo = FocusLockRepository(store, db) { wall }
        screener = CallScreener(
            repo, db.recentCalls(), isLocked = { locked },
            isEmergencyNumber = { it == "112" }, now = { wall }, onLogged = { logged++ },
        )
        settings()
    }

    @After fun tearDown() {
        db.close()
        scope.cancel()
    }

    private fun settings(window: Int = 180, threshold: Int = 2) = runBlocking {
        db.syncState().recordContacts(contactsJson("Mom" to mom))
        db.syncState().recordSettings(
            settingsJson().replace("\"repeat_call_window_seconds\": 180", "\"repeat_call_window_seconds\": $window")
                .replace("\"repeat_call_threshold\": 2", "\"repeat_call_threshold\": $threshold"),
            3,
        )
    }

    private fun incoming(number: String?) = runBlocking { screener.screenIncoming(number).ring }
    private fun outgoing(number: String?) = runBlocking { screener.checkOutgoing(number) }
    private fun after(seconds: Long) { wall = wall.plus(Duration.ofSeconds(seconds)) }

    private fun events() = runBlocking {
        db.outbox().peek(100).map { ApiJson.decodeFromString<CallIn>(it.payloadJson) }
    }

    private fun outcomes() = events().map { "${it.direction} ${it.outcome} ${it.phoneNumber}" }

    @Test fun unlockedPhoneFiltersAndLogsNothing() {
        locked = false
        runBlocking { screener.noteOutgoing("112") }
        assertEquals(IncomingDecision(ring = true, locked = false), runBlocking { screener.screenIncoming("+15550001111") })
        assertTrue(outgoing("+15550001111"))
        assertTrue(events().isEmpty())
        assertEquals(0, logged)
    }

    @Test fun strangersAreSilencedWithoutStoringTheirNumber() {
        assertFalse(incoming("+15550001111"))
        assertFalse(incoming(null)) // private number
        assertEquals(listOf("INCOMING REJECTED null", "INCOMING REJECTED null"), outcomes())
        assertEquals(2, logged)
    }

    @Test fun aContactsSecondCallWithinTheWindowRingsThrough() {
        assertFalse(incoming("09812345678"))
        after(120)
        assertTrue(incoming("+91 98123 45678"))
        assertEquals(listOf("INCOMING REJECTED $mom", "INCOMING RANG_THROUGH $mom"), outcomes())
    }

    @Test fun callsFurtherApartThanTheWindowAreEachSilenced() {
        assertFalse(incoming(mom))
        after(181)
        assertFalse(incoming(mom))
        after(60)
        assertTrue(incoming(mom)) // 2nd within 3 min of the previous one
    }

    @Test fun thresholdOfThreeNeedsThreeCallsInOneWindow() {
        settings(window = 300, threshold = 3)
        assertFalse(incoming(mom))
        after(100)
        assertFalse(incoming(mom))
        after(100)
        assertTrue(incoming(mom))
    }

    @Test fun emergencyServicesAlwaysGetThrough() {
        assertTrue(incoming("112"))
        assertTrue(runBlocking { screener.screenIncoming("+15550001111", emergencyCallback = true).ring })
        assertTrue(outgoing("112"))           // allowed, but logged by noteOutgoing only
        runBlocking { screener.noteOutgoing("112") }
        runBlocking { screener.noteOutgoing(mom) } // not an emergency call: nothing logged
        assertEquals(
            listOf("INCOMING EMERGENCY_SERVICE null", "INCOMING EMERGENCY_SERVICE null", "OUTGOING EMERGENCY_SERVICE null"),
            outcomes(),
        )
    }

    @Test fun onlyContactsCanBeCalled() {
        assertTrue(outgoing("9812345678"))
        assertFalse(outgoing("+15550001111"))
        assertEquals(listOf("OUTGOING RANG_THROUGH $mom", "OUTGOING REJECTED null"), outcomes())
    }

    @Test fun eventsUseTheServersClock() = runBlocking {
        db.syncState().recordStatus(statusJson(), T0.toEpochMilli(), 120_000) // phone is 2 min behind
        incoming("+15550001111")
        assertEquals(T0.plusSeconds(120), events().single().occurredAt)
    }

    @Test fun noContactsYetMeansNobodyGetsThrough() = runBlocking {
        db.syncState().recordContacts("[]")
        assertFalse(incoming(mom))
        assertFalse(incoming(mom))
        assertFalse(outgoing(mom))
    }
}

/** Phones from Phases 4–5 have a version-1 database; it must upgrade without losing the queue. */
@RunWith(AndroidJUnit4::class)
class DatabaseMigrationTest {
    @Test fun version1UpgradesToVersion2() {
        val ctx = ApplicationProvider.getApplicationContext<Context>()
        val file = ctx.getDatabasePath("migration-test.db").apply { parentFile?.mkdirs(); delete() }
        val schema = Json.parseToJsonElement(
            File("schemas/dev.focuslock.android.data.local.AppDatabase/1.json").readText(),
        ).jsonObject["database"]!!.jsonObject

        SQLiteDatabase.openOrCreateDatabase(file, null).use { old ->
            for (entity in schema["entities"]!!.jsonArray) {
                val e = entity.jsonObject
                val table = e["tableName"]!!.jsonPrimitive.content
                old.execSQL(e["createSql"]!!.jsonPrimitive.content.replace("\${TABLE_NAME}", table))
                e["indices"]?.jsonArray?.forEach {
                    old.execSQL(it.jsonObject["createSql"]!!.jsonPrimitive.content.replace("\${TABLE_NAME}", table))
                }
            }
            schema["setupQueries"]!!.jsonArray.forEach { old.execSQL(it.jsonPrimitive.content) }
            old.execSQL(
                "INSERT INTO outbox (kind, client_event_id, payload_json, created_at, attempts) " +
                    "VALUES ('FAILSAFE', 'abc', '{}', 1, 0)",
            )
            old.execSQL("INSERT INTO sync_state (id, server_offset_ms, settings_version) VALUES (0, 0, 3)")
            old.version = 1
        }

        val db = Room.databaseBuilder(ctx, AppDatabase::class.java, file.absolutePath)
            .allowMainThreadQueries().build()
        runBlocking {
            assertEquals(1, db.outbox().count())
            val row = db.syncState().get()!!
            assertEquals(3, row.settingsVersion)
            assertNull(row.contactsJson) // fetched on the next refresh
            assertEquals(0, db.recentCalls().countSince("+919812345678", 0))
        }
        db.close()
    }
}
