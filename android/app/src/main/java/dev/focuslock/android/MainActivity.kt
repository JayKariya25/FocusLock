package dev.focuslock.android

import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import dev.focuslock.android.ui.FocusLockRoot
import dev.focuslock.android.ui.MainViewModel
import dev.focuslock.android.ui.theme.FocusLockTheme
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val vm: MainViewModel by viewModels {
        MainViewModel.Factory((application as FocusLockApp).repository, allowCleartext = BuildConfig.DEBUG)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        setContent {
            FocusLockTheme {
                FocusLockRoot(
                    vm = vm,
                    defaultServerUrl = BuildConfig.DEFAULT_SERVER_URL,
                    defaultDeviceName = "${Build.MANUFACTURER.replaceFirstChar(Char::uppercase)} ${Build.MODEL}",
                    debug = BuildConfig.DEBUG,
                )
            }
        }
        // Poll every 15 s while visible. WorkManager covers the background.
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                while (true) {
                    vm.refresh()
                    delay(POLL_MS)
                }
            }
        }
    }

    private companion object {
        const val POLL_MS = 15_000L
    }
}
