package dev.focuslock.android.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Surface
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.delay
import java.time.Instant

@Composable
fun FocusLockRoot(vm: MainViewModel, defaultServerUrl: String, defaultDeviceName: String, debug: Boolean) {
    val state by vm.state.collectAsStateWithLifecycle()
    // One-second tick for countdowns; only runs while this screen is composed.
    val now by produceState(Instant.now()) {
        while (true) {
            delay(1_000)
            value = Instant.now()
        }
    }
    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        val device = state.device
        when {
            device == null -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                CircularProgressIndicator()
            }
            device.revoked -> RevokedScreen(onPairAgain = vm::pairAgain)
            device.pairing == null -> PairScreen(
                defaultUrl = device.lastServerUrl ?: defaultServerUrl,
                defaultName = device.lastDeviceName ?: defaultDeviceName,
                ui = state.pair,
                onEdited = vm::clearPairError,
                onPair = vm::pair,
            )
            else -> StatusScreen(
                snapshot = state.snapshot,
                pendingEvents = state.pendingEvents,
                refreshing = state.refreshing,
                otp = state.otp,
                deviceName = device.pairing.deviceName,
                serverUrl = device.pairing.serverUrl,
                debug = debug,
                now = now,
                onRefresh = vm::refreshAsync,
                onRedeem = vm::redeem,
                onOtpEdited = vm::clearOtpMessage,
                onForget = vm::forget,
            )
        }
    }
}
