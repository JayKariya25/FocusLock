package dev.focuslock.android.lock

import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.longPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import kotlinx.coroutines.flow.first

/** Persists [FailsafeState] so the failsafe timer survives app restarts and reboots. */
class LockStore(private val store: DataStore<Preferences>) {
    suspend fun load(): FailsafeState {
        val p = store.data.first()
        return FailsafeState(
            offlineMs = p[OFFLINE_MS] ?: 0,
            lastTickElapsed = p[LAST_TICK],
            bootCount = p[BOOT_COUNT],
            lastContactSeen = p[CONTACT_SEEN],
            eventId = p[EVENT_ID],
            startedAt = p[STARTED_AT],
        )
    }

    suspend fun save(s: FailsafeState) {
        store.edit { p ->
            p[OFFLINE_MS] = s.offlineMs
            p.setOrRemove(LAST_TICK, s.lastTickElapsed)
            p.setOrRemove(BOOT_COUNT, s.bootCount)
            p.setOrRemove(CONTACT_SEEN, s.lastContactSeen)
            p.setOrRemove(EVENT_ID, s.eventId)
            p.setOrRemove(STARTED_AT, s.startedAt)
        }
    }

    private fun <T> androidx.datastore.preferences.core.MutablePreferences.setOrRemove(
        key: Preferences.Key<T>, value: T?,
    ) {
        if (value == null) remove(key) else set(key, value)
    }

    private companion object {
        val OFFLINE_MS = longPreferencesKey("offline_ms")
        val LAST_TICK = longPreferencesKey("last_tick_elapsed")
        val BOOT_COUNT = intPreferencesKey("boot_count")
        val CONTACT_SEEN = longPreferencesKey("last_contact_seen")
        val EVENT_ID = stringPreferencesKey("failsafe_event_id")
        val STARTED_AT = longPreferencesKey("failsafe_started_at")
    }
}
