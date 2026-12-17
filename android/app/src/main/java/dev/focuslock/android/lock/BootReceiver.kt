package dev.focuslock.android.lock

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import dev.focuslock.android.FocusLockApp

/**
 * After a reboot or an app update, re-applies the lock and restarts [LockService]. (Starting
 * the process already does most of it; this makes sure the process starts.)
 */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            Intent.ACTION_BOOT_COMPLETED, Intent.ACTION_MY_PACKAGE_REPLACED ->
                (context.applicationContext as FocusLockApp).container.lockEnforcer.requestEnforce()
        }
    }
}
