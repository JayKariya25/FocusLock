package dev.focuslock.android

import android.content.Context
import android.os.SystemClock
import android.provider.Settings
import androidx.datastore.preferences.core.PreferenceDataStoreFactory
import androidx.datastore.preferences.preferencesDataStoreFile
import androidx.room.Room
import dev.focuslock.android.call.CallRoles
import dev.focuslock.android.call.CallScreener
import dev.focuslock.android.call.EmergencyNumbers
import dev.focuslock.android.data.FocusLockRepository
import dev.focuslock.android.data.local.AppDatabase
import dev.focuslock.android.data.local.DeviceStore
import dev.focuslock.android.data.local.KeystoreTokenCipher
import dev.focuslock.android.lock.DpmDeviceController
import dev.focuslock.android.lock.LockDecision
import dev.focuslock.android.lock.LockEnforcer
import dev.focuslock.android.lock.LockService
import dev.focuslock.android.lock.LockStore
import dev.focuslock.android.sync.SyncScheduler
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

/** Hand-wired dependencies; one instance per process (small app, no DI framework needed). */
class AppContainer(context: Context) {
    private val app = context.applicationContext

    /** Lives as long as the process. */
    val appScope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    val database: AppDatabase =
        Room.databaseBuilder(app, AppDatabase::class.java, "focuslock.db").build()

    val deviceStore = DeviceStore(
        PreferenceDataStoreFactory.create { app.preferencesDataStoreFile("device") },
        KeystoreTokenCipher(),
    )

    val repository = FocusLockRepository(deviceStore, database)

    val syncScheduler = SyncScheduler(app)

    val deviceController = DpmDeviceController(app)

    val callRoles = CallRoles(app)

    val lockEnforcer = LockEnforcer(
        repo = repository,
        controller = deviceController,
        store = LockStore(PreferenceDataStoreFactory.create { app.preferencesDataStoreFile("lock") }),
        scope = appScope,
        elapsed = SystemClock::elapsedRealtime,
        bootCount = { Settings.Global.getInt(app.contentResolver, Settings.Global.BOOT_COUNT, -1) },
        onActive = { active -> LockService.setActive(app, active) },
        callRolesHeld = callRoles::allHeld,
    )

    val callScreener = CallScreener(
        repo = repository,
        recent = database.recentCalls(),
        // Re-evaluated per call, so it's right even if the process was just started for it.
        isLocked = { lockEnforcer.enforce() == LockDecision.Locked && lockEnforcer.state.value.deviceOwner },
        isEmergencyNumber = EmergencyNumbers(app)::isEmergency,
        onLogged = { appScope.launch { repository.refresh() } },
    )
}
