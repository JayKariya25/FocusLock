package dev.focuslock.android.ui

import androidx.activity.compose.BackHandler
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
fun FocusLockRoot(
    vm: MainViewModel,
    defaultServerUrl: String,
    defaultDeviceName: String,
    debug: Boolean,
    onSetUpCalls: () -> Unit = {},
) {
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
        // Offered only while unpaired, when FocusLock enforces nothing anyway.
        val removeOwner = if (state.lock.deviceOwner) vm::removeDeviceOwner else null
        when {
            device == null -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                CircularProgressIndicator()
            }
            device.revoked -> RevokedScreen(onPairAgain = vm::pairAgain, onRemoveOwner = removeOwner)
            device.pairing == null -> PairScreen(
                defaultUrl = device.lastServerUrl ?: defaultServerUrl,
                defaultName = device.lastDeviceName ?: defaultDeviceName,
                ui = state.pair,
                onEdited = vm::clearPairError,
                onPair = vm::pair,
                onRemoveOwner = removeOwner,
            )
            state.report.open -> {
                BackHandler(onBack = vm::closeReport)
                ReportScreen(
                    ui = state.report,
                    onClose = vm::closeReport,
                    onMonth = vm::showReportMonth,
                    onRetry = vm::retryReport,
                )
            }
            else -> StatusScreen(
                snapshot = state.snapshot,
                pendingEvents = state.pendingEvents,
                refreshing = state.refreshing,
                otp = state.otp,
                deviceName = device.pairing.deviceName,
                serverUrl = device.pairing.serverUrl,
                debug = debug,
                now = now,
                lock = state.lock,
                onRefresh = vm::refreshAsync,
                onRedeem = vm::redeem,
                onOtpEdited = vm::clearOtpMessage,
                onForget = vm::forget,
                onSetUpCalls = onSetUpCalls,
                callBlocked = state.callBlocked,
                onOpenReport = vm::openReport,
            )
        }
    }
}
