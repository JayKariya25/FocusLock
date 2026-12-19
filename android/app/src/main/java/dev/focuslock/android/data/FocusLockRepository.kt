package dev.focuslock.android.data

import android.util.Log
import dev.focuslock.android.core.ServerClock
import dev.focuslock.android.data.api.ApiClient
import dev.focuslock.android.data.api.ApiException
import dev.focuslock.android.data.api.ApiJson
import dev.focuslock.android.data.api.CallIn
import dev.focuslock.android.data.api.ContactOut
import dev.focuslock.android.data.api.EventSyncIn
import dev.focuslock.android.data.api.FailsafeIn
import dev.focuslock.android.data.api.FocusLockApi
import dev.focuslock.android.data.api.MonthlyReportOut
import dev.focuslock.android.data.api.OtpRedeemIn
import dev.focuslock.android.data.api.PairingClaimIn
import dev.focuslock.android.data.api.SettingsOut
import dev.focuslock.android.data.api.StatusOut
import dev.focuslock.android.data.api.apiCall
import dev.focuslock.android.data.local.AppDatabase
import dev.focuslock.android.data.local.DeviceState
import dev.focuslock.android.data.local.DeviceStore
import dev.focuslock.android.data.local.OutboxEntity
import dev.focuslock.android.data.local.Pairing
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import java.time.Instant
import java.util.UUID

/** Everything the UI shows, as last received from the backend. */
data class SyncSnapshot(
    val status: StatusOut? = null,
    val statusAt: Instant? = null,
    val clock: ServerClock = ServerClock(),
    val settings: SettingsOut? = null,
    /** Emergency contacts; null until fetched once. */
    val contacts: List<ContactOut>? = null,
    val lastContactAt: Instant? = null,
    val lastAttemptAt: Instant? = null,
    val lastError: String? = null,
) {
    /** The last attempt failed; what's shown may be out of date. */
    val offline: Boolean get() = lastError != null
}

sealed interface RefreshOutcome {
    data object Ok : RefreshOutcome
    data object NotPaired : RefreshOutcome
    data object Revoked : RefreshOutcome
    data class Failed(val error: ApiException) : RefreshOutcome
}

/**
 * Single source of truth on the phone: talks to the backend, caches the answer in Room so the
 * app still shows something offline, and drains the offline event queue.
 */
class FocusLockRepository(
    private val deviceStore: DeviceStore,
    private val db: AppDatabase,
    private val apiFactory: (HttpUrl, () -> String?) -> FocusLockApi = ApiClient::create,
    private val now: () -> Instant = Instant::now,
) {
    private val mutex = Mutex()
    private var cachedApi: Pair<Pairing, FocusLockApi>? = null

    val device: Flow<DeviceState> = deviceStore.state

    val snapshot: Flow<SyncSnapshot> = db.syncState().observe().map { row ->
        if (row == null) return@map SyncSnapshot()
        SyncSnapshot(
            status = row.statusJson?.let { decodeOrNull<StatusOut>(it) },
            statusAt = row.statusAt?.let(Instant::ofEpochMilli),
            clock = ServerClock(row.serverOffsetMs),
            settings = row.settingsJson?.let { decodeOrNull<SettingsOut>(it) },
            contacts = row.contactsJson?.let { decodeOrNull<List<ContactOut>>(it) },
            lastContactAt = row.lastContactAt?.let(Instant::ofEpochMilli),
            lastAttemptAt = row.lastAttemptAt?.let(Instant::ofEpochMilli),
            lastError = row.lastError,
        )
    }

    val pendingEvents: Flow<Int> = db.outbox().observeCount()

    // --- pairing -----------------------------------------------------------------------------

    /** Trades a dashboard pairing code for a device token. Throws [ApiException]. */
    suspend fun pair(serverUrl: HttpUrl, code: String, deviceName: String) = mutex.withLock {
        val api = apiFactory(serverUrl) { null }
        val claimed = apiCall { api.claim(PairingClaimIn(code, deviceName.trim())) }
        if (claimed.device.kind != "ANDROID") {
            throw ApiException.Rejected(400, "wrong_device_kind",
                "That code is for a Mac. On the dashboard choose \"Pair a phone\".")
        }
        db.syncState().clear()
        deviceStore.save(Pairing(serverUrl.toString(), claimed.device.id, claimed.device.name, claimed.token))
        cachedApi = null
    }

    /** Debug builds only: forget the pairing and every cached value. */
    suspend fun forget() = mutex.withLock {
        deviceStore.clear()
        db.syncState().clear()
        db.outbox().clear()
        db.recentCalls().clear()
        cachedApi = null
    }

    suspend fun acknowledgeRevoked() = deviceStore.acknowledgeRevoked()

    // --- sync ----------------------------------------------------------------------------------

    /**
     * Fetches `/state` (and `/settings` + `/contacts` when the config changed: adding or
     * removing a contact also bumps `config_version`), then drains the outbox.
     */
    suspend fun refresh(): RefreshOutcome = mutex.withLock {
        val pairing = deviceStore.current() ?: return RefreshOutcome.NotPaired
        val api = apiFor(pairing)
        try {
            val status = fetchStatus { api.state() }
            val cached = db.syncState().get()
            if (cached?.settingsVersion != status.configVersion || cached?.contactsJson == null) {
                // Contacts first: settings_version is only advanced once both are stored.
                val contacts = apiCall { api.contacts() }
                db.syncState().recordContacts(ApiJson.encodeToString(contacts))
                val settings = apiCall { api.settings() }
                db.syncState().recordSettings(ApiJson.encodeToString(settings), settings.configVersion)
            }
            flushLocked(api)
            RefreshOutcome.Ok
        } catch (e: ApiException.Unauthorized) {
            onRevoked()
            RefreshOutcome.Revoked
        } catch (e: ApiException) {
            db.syncState().recordFailure(now().toEpochMilli(), e.message ?: "error")
            RefreshOutcome.Failed(e)
        }
    }

    /** Redeems an emergency code typed on the phone. Throws [ApiException]. */
    suspend fun redeem(code: String): StatusOut = mutex.withLock {
        val pairing = deviceStore.current() ?: throw ApiException.Unauthorized("not_paired", "Not paired")
        val api = apiFor(pairing)
        try {
            fetchStatus { api.redeem(OtpRedeemIn(code)) }
        } catch (e: ApiException.Unauthorized) {
            onRevoked()
            throw e
        } catch (e: ApiException.Unavailable) {
            db.syncState().recordFailure(now().toEpochMilli(), e.message ?: "error")
            throw e
        }
    }

    /**
     * The monthly report, fetched when it's opened (not cached: it's only useful online, and the
     * lock never depends on it). Not under [mutex], so a slow report can't hold up a refresh or
     * an emergency code. Throws [ApiException]; a revoked token is picked up by the next refresh.
     */
    suspend fun report(month: String?): MonthlyReportOut {
        val pairing = deviceStore.current() ?: throw ApiException.Unauthorized("not_paired", "Not paired")
        return apiCall { apiFor(pairing).report(month) }
    }

    // --- offline queue ----------------------------------------------------------------------

    suspend fun enqueueFailsafe(clientEventId: UUID, startedAt: Instant, endedAt: Instant?) {
        val payload = FailsafeIn(clientEventId.toString(), startedAt, endedAt)
        db.outbox().put(OutboxEntity(
            kind = OutboxEntity.FAILSAFE, clientEventId = payload.clientEventId,
            payloadJson = ApiJson.encodeToString(payload), createdAt = now().toEpochMilli(),
        ))
    }

    /** The cached emergency contacts (empty until fetched). */
    suspend fun contacts(): List<ContactOut> =
        db.syncState().get()?.contactsJson?.let { decodeOrNull<List<ContactOut>>(it) }.orEmpty()

    suspend fun enqueueCall(event: CallIn) {
        db.outbox().put(OutboxEntity(
            kind = OutboxEntity.CALL, clientEventId = event.clientEventId,
            payloadJson = ApiJson.encodeToString(event), createdAt = now().toEpochMilli(),
        ))
    }

    /**
     * Sends queued events in batches. A network/server failure leaves them queued. If the
     * backend refuses a batch (4xx), items are retried one by one so a single bad event can't
     * block the queue forever; only the refused ones are dropped.
     */
    private suspend fun flushLocked(api: FocusLockApi) {
        val outbox = db.outbox()
        while (true) {
            val batch = outbox.peek(BATCH)
            if (batch.isEmpty()) return
            try {
                send(api, batch)
                outbox.delete(batch.map { it.seq })
            } catch (e: ApiException.Rejected) {
                for (item in batch) {
                    try {
                        send(api, listOf(item))
                    } catch (single: ApiException.Rejected) {
                        Log.w(TAG, "Dropping queued ${item.kind} event: ${single.code}")
                    }
                    outbox.delete(listOf(item.seq))
                }
            } catch (e: ApiException.Unavailable) {
                outbox.markFailed(batch.map { it.seq }, e.message)
                throw e
            }
            db.syncState().recordContact(now().toEpochMilli())
            if (batch.size < BATCH) return
        }
    }

    private suspend fun send(api: FocusLockApi, items: List<OutboxEntity>) {
        val body = EventSyncIn(
            failsafeUnlocks = items.filter { it.kind == OutboxEntity.FAILSAFE }
                .map { ApiJson.decodeFromString<FailsafeIn>(it.payloadJson) },
            calls = items.filter { it.kind == OutboxEntity.CALL }
                .map { ApiJson.decodeFromString<CallIn>(it.payloadJson) },
        )
        apiCall { api.syncEvents(body) }
    }

    // --- helpers ------------------------------------------------------------------------------

    private suspend fun fetchStatus(call: suspend () -> StatusOut): StatusOut {
        val sentAt = now()
        val status = apiCall { call() }
        val receivedAt = now()
        val clock = ServerClock.estimate(status.serverTime, sentAt, receivedAt)
        db.syncState().recordStatus(
            ApiJson.encodeToString(status), receivedAt.toEpochMilli(), clock.offsetMillis,
        )
        return status
    }

    private suspend fun onRevoked() {
        deviceStore.markRevoked()
        db.syncState().clear()
        cachedApi = null
        // The outbox is kept: client_event_ids are per account, so events still reach the
        // backend after this phone is paired again.
    }

    private fun apiFor(pairing: Pairing): FocusLockApi {
        cachedApi?.let { (p, api) -> if (p == pairing) return api }
        return apiFactory(pairing.serverUrl.toHttpUrl()) { pairing.token }
            .also { cachedApi = pairing to it }
    }

    private inline fun <reified T> decodeOrNull(json: String): T? =
        runCatching { ApiJson.decodeFromString<T>(json) }.getOrNull()

    private companion object {
        const val TAG = "FocusLockRepo"
        const val BATCH = 200
    }
}
