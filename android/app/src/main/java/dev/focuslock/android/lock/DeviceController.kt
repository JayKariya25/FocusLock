package dev.focuslock.android.lock

import android.app.ActivityManager
import android.app.ActivityOptions
import android.Manifest
import android.app.admin.DevicePolicyManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.UserManager
import android.telecom.TelecomManager
import android.util.Log
import dev.focuslock.android.MainActivity
import dev.focuslock.android.admin.FocusLockAdminReceiver

/** The device-level side effects of locking. Behind an interface so the enforcer is testable. */
interface DeviceController {
    val isDeviceOwner: Boolean

    /** Lock Task allowlist + policies (idempotent). `paymentPackage` is skipped if not installed. */
    fun applyLocked(paymentPackage: String?)

    /** Removes every policy and leaves Lock Task Mode. FocusLock stays Device Owner. */
    fun applyUnlocked()

    /** [applyUnlocked] + [setDefaultAppsLocked] off, then gives up Device Owner. */
    fun releaseDeviceOwner()

    /**
     * Blocks Settings → Default apps, so the call-screening and call-redirection roles can't
     * be taken away from FocusLock between locks. Android 14+ only; a no-op before that.
     * Independent of locked/unlocked: it stays on while the phone is paired.
     */
    fun setDefaultAppsLocked(locked: Boolean)

    /**
     * Without Device Owner: switches FocusLock's Home alias off if it's still on (e.g. after
     * `dpm remove-active-admin`), so Home goes back to your launcher. Needs no special rights.
     */
    fun releaseHome()

    fun isInLockTask(): Boolean

    /** Brings the FocusLock screen to the front, already in Lock Task Mode. */
    fun showLockScreen()
}

class DpmDeviceController(context: Context) : DeviceController {
    private val app = context.applicationContext
    private val dpm = app.getSystemService(DevicePolicyManager::class.java)
    private val admin = FocusLockAdminReceiver.component(app)
    private val homeAlias = ComponentName(app, HOME_ALIAS)

    override val isDeviceOwner: Boolean get() = dpm.isDeviceOwnerApp(app.packageName)

    override fun applyLocked(paymentPackage: String?) {
        if (!isDeviceOwner) return
        val packages = lockTaskPackages(paymentPackage)
        if (!dpm.getLockTaskPackages(admin).contentEquals(packages)) {
            dpm.setLockTaskPackages(admin, packages)
        }
        // Home: back to FocusLock. Keyguard: your own PIN lock stays on. System info: clock
        // and battery. Global actions: the power menu. The notification shade stays off.
        dpm.setLockTaskFeatures(admin, LOCK_FEATURES)
        for (r in RESTRICTIONS) dpm.addUserRestriction(admin, r)
        dpm.setUninstallBlocked(admin, app.packageName, true)
        // Lock Task Mode hides notifications, including the phone app's incoming-call banner,
        // so a call allowed to ring needs its full screen opened (see FocusLockScreeningService).
        dpm.setPermissionGrantState(admin, app.packageName, Manifest.permission.READ_PHONE_STATE,
            DevicePolicyManager.PERMISSION_GRANT_STATE_GRANTED)
        // FocusLock is Home while locked, so it comes back after a reboot or the Home button.
        app.packageManager.setComponentEnabledSetting(
            homeAlias, PackageManager.COMPONENT_ENABLED_STATE_ENABLED, PackageManager.DONT_KILL_APP,
        )
        dpm.addPersistentPreferredActivity(admin, HOME_FILTER, homeAlias)
    }

    override fun applyUnlocked() {
        if (!isDeviceOwner) return
        // Leaving the lock makes Android close FocusLock's task. If you were looking at it,
        // reopen it afterwards so you can see why the phone just unlocked. Checked first: the
        // steps below pause the activity.
        val reopen = MainActivity.inFront && isInLockTask()
        // Emptying the allowlist also drops any running task out of Lock Task Mode, even when
        // FocusLock isn't in front (e.g. you're in the dialer when the target is met).
        if (dpm.getLockTaskPackages(admin).isNotEmpty()) dpm.setLockTaskPackages(admin, emptyArray())
        for (r in RESTRICTIONS) dpm.clearUserRestriction(admin, r)
        dpm.setUninstallBlocked(admin, app.packageName, false)
        dpm.clearPackagePersistentPreferredActivities(admin, app.packageName)
        app.packageManager.setComponentEnabledSetting(
            homeAlias, PackageManager.COMPONENT_ENABLED_STATE_DISABLED, PackageManager.DONT_KILL_APP,
        )
        // Delayed: started right away it would land in the task that's being closed.
        if (reopen) Handler(Looper.getMainLooper()).postDelayed(::reopenStatusScreen, REOPEN_DELAY_MS)
    }

    override fun releaseDeviceOwner() {
        if (!isDeviceOwner) return
        applyUnlocked()
        setDefaultAppsLocked(false)
        @Suppress("DEPRECATION") // still the only way for a Device Owner to step down by itself
        dpm.clearDeviceOwnerApp(app.packageName)
        Log.i(TAG, "Device Owner released")
    }

    override fun setDefaultAppsLocked(locked: Boolean) {
        if (!isDeviceOwner || Build.VERSION.SDK_INT < Build.VERSION_CODES.UPSIDE_DOWN_CAKE) return
        if (locked) {
            dpm.addUserRestriction(admin, UserManager.DISALLOW_CONFIG_DEFAULT_APPS)
        } else {
            dpm.clearUserRestriction(admin, UserManager.DISALLOW_CONFIG_DEFAULT_APPS)
        }
        Log.i(TAG, "Default apps ${if (locked) "blocked" else "allowed"}")
    }

    override fun releaseHome() {
        val pm = app.packageManager
        if (pm.getComponentEnabledSetting(homeAlias) != PackageManager.COMPONENT_ENABLED_STATE_ENABLED) return
        pm.setComponentEnabledSetting(homeAlias, PackageManager.COMPONENT_ENABLED_STATE_DISABLED, PackageManager.DONT_KILL_APP)
        Log.i(TAG, "Home alias switched off (no longer Device Owner)")
    }

    override fun isInLockTask(): Boolean =
        app.getSystemService(ActivityManager::class.java).lockTaskModeState != ActivityManager.LOCK_TASK_MODE_NONE

    override fun showLockScreen() {
        if (!isDeviceOwner || !dpm.isLockTaskPermitted(app.packageName)) return
        val intent = Intent(app, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)
        val options = ActivityOptions.makeBasic().setLockTaskEnabled(true)
        try {
            app.startActivity(intent, options.toBundle())
        } catch (e: RuntimeException) {
            Log.w(TAG, "Couldn't bring the lock screen to the front", e)
        }
    }

    private fun reopenStatusScreen() {
        try {
            app.startActivity(Intent(app, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (e: RuntimeException) {
            Log.w(TAG, "Couldn't reopen the status screen", e)
        }
    }

    /** FocusLock, the default phone app, and the payment app if it's installed. */
    private fun lockTaskPackages(paymentPackage: String?): Array<String> = buildList {
        add(app.packageName)
        app.getSystemService(TelecomManager::class.java)?.defaultDialerPackage?.let(::add)
        paymentPackage?.takeIf(::isInstalled)?.let(::add)
    }.distinct().toTypedArray()

    private fun isInstalled(pkg: String): Boolean = try {
        app.packageManager.getApplicationInfo(pkg, 0).enabled
    } catch (_: PackageManager.NameNotFoundException) {
        false
    }

    companion object {
        private const val TAG = "FocusLockLock"
        const val HOME_ALIAS = "dev.focuslock.android.LockHome"
        private const val REOPEN_DELAY_MS = 600L

        private const val LOCK_FEATURES =
            DevicePolicyManager.LOCK_TASK_FEATURE_HOME or
                DevicePolicyManager.LOCK_TASK_FEATURE_KEYGUARD or
                DevicePolicyManager.LOCK_TASK_FEATURE_SYSTEM_INFO or
                DevicePolicyManager.LOCK_TASK_FEATURE_GLOBAL_ACTIONS

        private val RESTRICTIONS = listOf(UserManager.DISALLOW_SAFE_BOOT, UserManager.DISALLOW_FACTORY_RESET)

        private val HOME_FILTER = IntentFilter(Intent.ACTION_MAIN).apply {
            addCategory(Intent.CATEGORY_HOME)
            addCategory(Intent.CATEGORY_DEFAULT)
        }
    }
}
