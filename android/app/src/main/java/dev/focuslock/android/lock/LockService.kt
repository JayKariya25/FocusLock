package dev.focuslock.android.lock

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.net.ConnectivityManager
import android.net.Network
import android.os.Build
import android.os.IBinder
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import dev.focuslock.android.FocusLockApp
import dev.focuslock.android.MainActivity
import dev.focuslock.android.R
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull

/**
 * Runs while the phone is paired and FocusLock is Device Owner. Polls the backend every 60 s,
 * and right away when the screen turns on or the network comes back, so Start Day locks the
 * phone within about a minute even when the app isn't open. Each poll also advances the
 * failsafe timer.
 *
 * Polls stall while the phone is in deep sleep. That's fine: the screen-on poll catches up
 * before anyone can use the phone.
 */
class LockService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val wake = Channel<Unit>(Channel.CONFLATED)

    private val screenReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            wake.trySend(Unit)
        }
    }
    private val networkCallback = object : ConnectivityManager.NetworkCallback() {
        override fun onAvailable(network: Network) {
            wake.trySend(Unit)
        }
    }

    override fun onCreate() {
        super.onCreate()
        running = true
        ServiceCompat.startForeground(this, NOTIFICATION_ID, notification(), foregroundType())
        ContextCompat.registerReceiver(
            this, screenReceiver,
            IntentFilter().apply {
                addAction(Intent.ACTION_SCREEN_ON)
                addAction(Intent.ACTION_USER_PRESENT)
            },
            ContextCompat.RECEIVER_NOT_EXPORTED,
        )
        getSystemService(ConnectivityManager::class.java).registerDefaultNetworkCallback(networkCallback)

        val container = (application as FocusLockApp).container
        scope.launch {
            while (true) {
                try {
                    container.repository.refresh()
                    container.lockEnforcer.enforce()
                } catch (e: Exception) {
                    if (e is kotlinx.coroutines.CancellationException) throw e
                    Log.w(TAG, "Tick failed", e)
                }
                withTimeoutOrNull(POLL_MS) { wake.receive() }
            }
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        // Every startForegroundService() call must be answered with startForeground().
        ServiceCompat.startForeground(this, NOTIFICATION_ID, notification(), foregroundType())
        return START_STICKY
    }

    override fun onDestroy() {
        running = false
        scope.cancel()
        unregisterReceiver(screenReceiver)
        getSystemService(ConnectivityManager::class.java).unregisterNetworkCallback(networkCallback)
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun notification(): Notification {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(
            NotificationChannel(CHANNEL, getString(R.string.lock_service_channel), NotificationManager.IMPORTANCE_MIN)
                .apply { setShowBadge(false) },
        )
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE,
        )
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(getString(R.string.lock_service_title))
            .setContentText(getString(R.string.lock_service_text))
            .setContentIntent(open)
            .setOngoing(true)
            .setSilent(true)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .build()
    }

    /** "System exempted" is the type meant for Device Owner apps (Android 14+). */
    private fun foregroundType(): Int =
        if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_SYSTEM_EXEMPTED else 0

    companion object {
        private const val TAG = "FocusLockService"
        private const val CHANNEL = "lock_service"
        private const val NOTIFICATION_ID = 1
        private const val POLL_MS = 60_000L

        @Volatile
        var running = false
            private set

        /** Starts or stops the service; called by [LockEnforcer] after every evaluation. */
        fun setActive(context: Context, active: Boolean) {
            val intent = Intent(context, LockService::class.java)
            when {
                active && !running -> try {
                    ContextCompat.startForegroundService(context, intent)
                } catch (e: IllegalStateException) {
                    // Background start refused; the next screen-on or app start retries.
                    Log.w(TAG, "Couldn't start the lock service", e)
                }
                !active && running -> context.stopService(intent)
            }
        }
    }
}
