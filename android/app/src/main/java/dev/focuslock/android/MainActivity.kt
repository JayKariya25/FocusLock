package dev.focuslock.android

import android.app.admin.DevicePolicyManager
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.util.Log
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import dev.focuslock.android.lock.LockDecision
import dev.focuslock.android.lock.LockState
import dev.focuslock.android.ui.FocusLockRoot
import dev.focuslock.android.ui.MainViewModel
import dev.focuslock.android.ui.theme.FocusLockTheme
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val container get() = (application as FocusLockApp).container

    private val vm: MainViewModel by viewModels {
        MainViewModel.Factory(
            container.repository,
            lockState = container.lockEnforcer.state,
            releaseDeviceOwner = container.lockEnforcer::releaseDeviceOwner,
            allowCleartext = BuildConfig.DEBUG,
        )
    }

    /** While locked, Back does nothing (Lock Task Mode would refuse to leave anyway). */
    private val blockBack = object : OnBackPressedCallback(false) {
        override fun handleOnBackPressed() = Unit
    }

    /** Roles already asked for in this round, so a "Don't allow" isn't asked again at once. */
    private val rolesAsked = mutableSetOf<String>()
    private val roleRequest = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        requestNextRole()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        onBackPressedDispatcher.addCallback(this, blockBack)
        handleIntent(intent)
        setContent {
            FocusLockTheme {
                FocusLockRoot(
                    vm = vm,
                    defaultServerUrl = BuildConfig.DEFAULT_SERVER_URL,
                    defaultDeviceName = "${Build.MANUFACTURER.replaceFirstChar(Char::uppercase)} ${Build.MODEL}",
                    debug = BuildConfig.DEBUG,
                    onSetUpCalls = ::setUpCallFiltering,
                )
            }
        }
        // Poll every 15 s while visible. The lock service (or WorkManager) covers the background.
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                while (true) {
                    vm.refresh()
                    delay(POLL_MS)
                }
            }
        }
        // Enter or leave Lock Task Mode whenever the decision changes while we're in front.
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.RESUMED) {
                container.lockEnforcer.state.collect(::syncLockTask)
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleIntent(intent)
    }

    private fun handleIntent(intent: Intent?) {
        if (intent?.getBooleanExtra(EXTRA_CALL_BLOCKED, false) == true) {
            intent.removeExtra(EXTRA_CALL_BLOCKED)
            vm.showCallBlocked()
        }
    }

    override fun onResume() {
        super.onResume()
        inFront = true
        // Picks up call roles granted or removed elsewhere (Settings → Default apps, adb).
        container.lockEnforcer.requestEnforce()
    }

    /** Asks for each missing call role in turn (one system dialog each). */
    private fun setUpCallFiltering() {
        rolesAsked.clear()
        requestNextRole()
    }

    private fun requestNextRole() {
        val next = container.callRoles.missing().firstOrNull { it !in rolesAsked }
        if (next == null) {
            container.lockEnforcer.requestEnforce()
            return
        }
        rolesAsked += next
        try {
            roleRequest.launch(container.callRoles.requestIntent(next))
        } catch (e: RuntimeException) {
            Log.w("FocusLockCalls", "Couldn't ask for $next", e)
        }
    }

    override fun onPause() {
        inFront = false
        super.onPause()
    }

    private fun syncLockTask(state: LockState) {
        val pin = state.deviceOwner && state.decision == LockDecision.Locked
        blockBack.isEnabled = pin
        val pinned = container.deviceController.isInLockTask()
        try {
            if (pin && !pinned) {
                // Only when allowlisted: otherwise Android would show the "pin this app?" prompt.
                val dpm = getSystemService(DevicePolicyManager::class.java)
                if (dpm.isLockTaskPermitted(packageName)) startLockTask()
            } else if (!pin && pinned) {
                stopLockTask()
            }
        } catch (e: RuntimeException) {
            Log.w("FocusLockLock", "Lock task change failed", e)
        }
    }

    companion object {
        private const val POLL_MS = 15_000L

        /** Set by FocusLockRedirectionService after it cancelled a call. */
        const val EXTRA_CALL_BLOCKED = "dev.focuslock.android.CALL_BLOCKED"

        /** Whether the FocusLock screen is in front (read by the lock controller). */
        @Volatile
        var inFront = false
            private set
    }
}
