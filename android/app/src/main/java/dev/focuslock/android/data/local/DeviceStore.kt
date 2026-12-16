package dev.focuslock.android.data.local

import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map

data class Pairing(
    val serverUrl: String,
    val deviceId: Int,
    val deviceName: String,
    val token: String,
)

/** What the app knows about its own pairing. */
data class DeviceState(
    val pairing: Pairing?,
    /** The backend rejected the token (unpaired from the dashboard). */
    val revoked: Boolean,
    /** Kept after unpairing to pre-fill the pairing form. */
    val lastServerUrl: String?,
    val lastDeviceName: String?,
)

/** Pairing details in DataStore. The token is stored encrypted ([TokenCipher]). */
class DeviceStore(private val store: DataStore<Preferences>, private val cipher: TokenCipher) {
    val state: Flow<DeviceState> = store.data.map { prefs ->
        val url = prefs[SERVER_URL]
        val id = prefs[DEVICE_ID]
        val name = prefs[DEVICE_NAME]
        val token = prefs[TOKEN]?.let(cipher::decrypt)
        val pairing = if (url != null && id != null && name != null && token != null) {
            Pairing(url, id, name, token)
        } else null
        DeviceState(pairing, revoked = prefs[REVOKED] == true, lastServerUrl = url, lastDeviceName = name)
    }

    suspend fun current(): Pairing? = state.first().pairing

    suspend fun save(pairing: Pairing) {
        val encrypted = cipher.encrypt(pairing.token)
        store.edit {
            it[SERVER_URL] = pairing.serverUrl
            it[DEVICE_ID] = pairing.deviceId
            it[DEVICE_NAME] = pairing.deviceName
            it[TOKEN] = encrypted
            it[REVOKED] = false
        }
    }

    /** Drops the token but keeps the URL and name, so pairing again is quick. */
    suspend fun markRevoked() {
        store.edit {
            it.remove(TOKEN)
            it.remove(DEVICE_ID)
            it[REVOKED] = true
        }
    }

    /** Back to the pairing screen (after "Pair again"). */
    suspend fun acknowledgeRevoked() {
        store.edit { it[REVOKED] = false }
    }

    suspend fun clear() {
        store.edit { it.clear() }
    }

    private companion object {
        val SERVER_URL = stringPreferencesKey("server_url")
        val DEVICE_ID = intPreferencesKey("device_id")
        val DEVICE_NAME = stringPreferencesKey("device_name")
        val TOKEN = stringPreferencesKey("token_enc")
        val REVOKED = booleanPreferencesKey("revoked")
    }
}
