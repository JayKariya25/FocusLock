package dev.focuslock.android.data.local

import androidx.room.AutoMigration
import androidx.room.ColumnInfo
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Index
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.RoomDatabase
import androidx.room.Transaction
import kotlinx.coroutines.flow.Flow

/**
 * Offline queue of events the backend must eventually hear about (failsafe unlocks from
 * Phase 5, screened calls from Phase 6). Sent in order via `POST /events/sync`.
 *
 * `client_event_id` is unique: re-queuing the same event (e.g. a failsafe that has now ended)
 * replaces the unsent row, and the backend upserts by the same id.
 */
@Entity(tableName = "outbox", indices = [Index(value = ["client_event_id"], unique = true)])
data class OutboxEntity(
    @PrimaryKey(autoGenerate = true) val seq: Long = 0,
    val kind: String,
    @ColumnInfo(name = "client_event_id") val clientEventId: String,
    @ColumnInfo(name = "payload_json") val payloadJson: String,
    @ColumnInfo(name = "created_at") val createdAt: Long,
    val attempts: Int = 0,
    @ColumnInfo(name = "last_error") val lastError: String? = null,
) {
    companion object {
        const val FAILSAFE = "FAILSAFE"
        const val CALL = "CALL"
    }
}

/** Single row (id = 0): the last status/settings from the backend and sync bookkeeping. */
@Entity(tableName = "sync_state")
data class SyncStateEntity(
    @PrimaryKey val id: Int = 0,
    @ColumnInfo(name = "status_json") val statusJson: String? = null,
    @ColumnInfo(name = "status_at") val statusAt: Long? = null,
    @ColumnInfo(name = "server_offset_ms") val serverOffsetMs: Long = 0,
    @ColumnInfo(name = "settings_json") val settingsJson: String? = null,
    @ColumnInfo(name = "settings_version") val settingsVersion: Int? = null,
    /** Emergency contacts (JSON list), fetched together with the settings. */
    @ColumnInfo(name = "contacts_json") val contactsJson: String? = null,
    /** Last successful backend contact (wall clock, ms). Phase 5's failsafe timer reads this. */
    @ColumnInfo(name = "last_contact_at") val lastContactAt: Long? = null,
    @ColumnInfo(name = "last_attempt_at") val lastAttemptAt: Long? = null,
    @ColumnInfo(name = "last_error") val lastError: String? = null,
)

/**
 * Incoming calls from emergency contacts while locked, for the repeat-call rule (spec 4.7).
 * Only contacts' numbers are stored, and rows older than an hour are pruned.
 */
@Entity(tableName = "recent_calls", indices = [Index(value = ["number"])])
data class RecentCallEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    /** The contact's E.164 number. */
    val number: String,
    @ColumnInfo(name = "at_ms") val atMs: Long,
)

@Dao
interface RecentCallDao {
    @Insert
    suspend fun insert(call: RecentCallEntity)

    @Query("SELECT COUNT(*) FROM recent_calls WHERE number = :number AND at_ms > :sinceMs")
    suspend fun countSince(number: String, sinceMs: Long): Int

    @Query("DELETE FROM recent_calls WHERE at_ms < :beforeMs")
    suspend fun prune(beforeMs: Long)

    @Query("DELETE FROM recent_calls")
    suspend fun clear()
}

@Dao
interface OutboxDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun put(event: OutboxEntity)

    @Query("SELECT * FROM outbox ORDER BY seq LIMIT :limit")
    suspend fun peek(limit: Int): List<OutboxEntity>

    @Query("DELETE FROM outbox WHERE seq IN (:seqs)")
    suspend fun delete(seqs: List<Long>)

    @Query("UPDATE outbox SET attempts = attempts + 1, last_error = :error WHERE seq IN (:seqs)")
    suspend fun markFailed(seqs: List<Long>, error: String?)

    @Query("SELECT COUNT(*) FROM outbox")
    fun observeCount(): Flow<Int>

    @Query("SELECT COUNT(*) FROM outbox")
    suspend fun count(): Int

    @Query("DELETE FROM outbox")
    suspend fun clear()
}

@Dao
abstract class SyncStateDao {
    @Query("SELECT * FROM sync_state WHERE id = 0")
    abstract fun observe(): Flow<SyncStateEntity?>

    @Query("SELECT * FROM sync_state WHERE id = 0")
    abstract suspend fun get(): SyncStateEntity?

    @Query("INSERT OR IGNORE INTO sync_state (id, server_offset_ms) VALUES (0, 0)")
    protected abstract suspend fun ensureRow()

    @Query(
        "UPDATE sync_state SET status_json = :json, status_at = :at, server_offset_ms = :offset, " +
            "last_contact_at = :at, last_attempt_at = :at, last_error = NULL WHERE id = 0"
    )
    protected abstract suspend fun updateStatus(json: String, at: Long, offset: Long)

    @Query("UPDATE sync_state SET settings_json = :json, settings_version = :version WHERE id = 0")
    protected abstract suspend fun updateSettings(json: String, version: Int)

    @Query("UPDATE sync_state SET contacts_json = :json WHERE id = 0")
    protected abstract suspend fun updateContacts(json: String)

    @Query("UPDATE sync_state SET last_contact_at = :at, last_attempt_at = :at, last_error = NULL WHERE id = 0")
    protected abstract suspend fun updateContact(at: Long)

    @Query("UPDATE sync_state SET last_attempt_at = :at, last_error = :error WHERE id = 0")
    protected abstract suspend fun updateFailure(at: Long, error: String)

    @Query("DELETE FROM sync_state")
    abstract suspend fun clear()

    @Transaction
    open suspend fun recordStatus(json: String, at: Long, offset: Long) {
        ensureRow(); updateStatus(json, at, offset)
    }

    @Transaction
    open suspend fun recordSettings(json: String, version: Int) {
        ensureRow(); updateSettings(json, version)
    }

    @Transaction
    open suspend fun recordContacts(json: String) {
        ensureRow(); updateContacts(json)
    }

    @Transaction
    open suspend fun recordContact(at: Long) {
        ensureRow(); updateContact(at)
    }

    @Transaction
    open suspend fun recordFailure(at: Long, error: String) {
        ensureRow(); updateFailure(at, error)
    }
}

/** v2 (Phase 6): `sync_state.contacts_json` and `recent_calls`. */
@Database(
    entities = [OutboxEntity::class, SyncStateEntity::class, RecentCallEntity::class],
    version = 2,
    exportSchema = true,
    autoMigrations = [AutoMigration(from = 1, to = 2)],
)
abstract class AppDatabase : RoomDatabase() {
    abstract fun outbox(): OutboxDao
    abstract fun syncState(): SyncStateDao
    abstract fun recentCalls(): RecentCallDao
}
