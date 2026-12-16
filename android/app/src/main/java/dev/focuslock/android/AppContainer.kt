package dev.focuslock.android

import android.content.Context
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import androidx.datastore.preferences.preferencesDataStoreFile
import androidx.room.Room
import dev.focuslock.android.data.FocusLockRepository
import dev.focuslock.android.data.local.AppDatabase
import dev.focuslock.android.data.local.DeviceStore
import dev.focuslock.android.data.local.KeystoreTokenCipher
import dev.focuslock.android.sync.SyncScheduler

/** Hand-wired dependencies; one instance per process (small app, no DI framework needed). */
class AppContainer(context: Context) {
    private val app = context.applicationContext

    val database: AppDatabase =
        Room.databaseBuilder(app, AppDatabase::class.java, "focuslock.db").build()

    val deviceStore = DeviceStore(
        PreferenceDataStoreFactory.create { app.preferencesDataStoreFile("device") },
        KeystoreTokenCipher(),
    )

    val repository = FocusLockRepository(deviceStore, database)

    val syncScheduler = SyncScheduler(app)
}
