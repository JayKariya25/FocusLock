package dev.focuslock.android.debug

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.util.Log
import dev.focuslock.android.FocusLockApp
import dev.focuslock.android.lock.DpmDeviceController
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

/**
 * Debug builds only (this file is in src/debug). Only `adb` can send these: the manifest
 * requires the sender to hold DUMP, which normal apps can't get. See docs/RECOVERY.md.
 *
 *   adb shell am broadcast -a dev.focuslock.android.debug.KILL_SWITCH -p dev.focuslock.android
 *   adb shell am broadcast -a dev.focuslock.android.debug.ADD_OFFLINE --ei minutes 180 -p dev.focuslock.android
 */
class DebugReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            KILL_SWITCH -> killSwitch(context)
            ADD_OFFLINE -> {
                val minutes = intent.getIntExtra("minutes", 0)
                Log.i(TAG, "Adding $minutes min of offline time")
                val pending = goAsync()
                val enforcer = (context.applicationContext as FocusLockApp).container.lockEnforcer
                CoroutineScope(Dispatchers.Default).launch {
                    try {
                        enforcer.addOfflineTime(minutes)
                    } finally {
                        pending.finish()
                    }
                }
            }
        }
    }

    /**
     * Doesn't go through the app's container on purpose: it has to work even if the rest of
     * the app is broken. Uses a fresh controller and logs every step.
     */
    private fun killSwitch(context: Context) {
        Log.w(TAG, "KILL SWITCH received")
        val controller = DpmDeviceController(context)
        if (!controller.isDeviceOwner) {
            Log.w(TAG, "Not Device Owner: nothing to do")
            return
        }
        runStep("leave Lock Task Mode + clear policies") { controller.applyUnlocked() }
        runStep("allow Default apps again") { controller.setDefaultAppsLocked(false) }
        runStep("clearDeviceOwnerApp") { controller.releaseDeviceOwner() }
        Log.w(TAG, "Done. Device Owner now: ${controller.isDeviceOwner}")
        // Lets the app notice (stops the background service, updates the screen).
        runStep("notify app") {
            (context.applicationContext as FocusLockApp).container.lockEnforcer.requestEnforce()
        }
    }

    private fun runStep(name: String, step: () -> Unit) {
        try {
            step()
            Log.w(TAG, "ok: $name")
        } catch (e: RuntimeException) {
            Log.e(TAG, "FAILED: $name", e)
        }
    }

    companion object {
        private const val TAG = "FocusLockKill"
        const val KILL_SWITCH = "dev.focuslock.android.debug.KILL_SWITCH"
        const val ADD_OFFLINE = "dev.focuslock.android.debug.ADD_OFFLINE"
    }
}
