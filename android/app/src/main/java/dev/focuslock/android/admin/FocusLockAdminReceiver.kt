package dev.focuslock.android.admin

import android.app.admin.DeviceAdminReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import dev.focuslock.android.FocusLockApp

/**
 * The admin component `adb shell dpm set-device-owner` points at. FocusLock declares no
 * classic device-admin policies; everything it does needs Device Owner.
 */
class FocusLockAdminReceiver : DeviceAdminReceiver() {
    /** Device Owner was just granted: start enforcing without waiting for the next tick. */
    override fun onEnabled(context: Context, intent: Intent) {
        (context.applicationContext as FocusLockApp).container.lockEnforcer.requestEnforce()
    }

    companion object {
        fun component(context: Context) = ComponentName(context, FocusLockAdminReceiver::class.java)
    }
}
