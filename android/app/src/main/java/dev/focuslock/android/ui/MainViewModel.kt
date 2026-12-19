package dev.focuslock.android.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import dev.focuslock.android.core.PairingInput
import dev.focuslock.android.data.FocusLockRepository
import dev.focuslock.android.data.SyncSnapshot
import dev.focuslock.android.data.api.ApiException
import dev.focuslock.android.data.api.MonthlyReportOut
import dev.focuslock.android.data.local.DeviceState
import dev.focuslock.android.lock.LockState
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class PairUi(val busy: Boolean = false, val error: String? = null)

data class OtpUi(val busy: Boolean = false, val error: String? = null, val success: Boolean = false)

/** The monthly report screen. [month] null = the current month. */
data class ReportUi(
    val open: Boolean = false,
    val month: String? = null,
    val loading: Boolean = false,
    val data: MonthlyReportOut? = null,
    val error: String? = null,
)

data class UiState(
    /** null until DataStore has been read once (avoids flashing the pairing screen). */
    val device: DeviceState? = null,
    val snapshot: SyncSnapshot = SyncSnapshot(),
    val pendingEvents: Int = 0,
    val refreshing: Boolean = false,
    val pair: PairUi = PairUi(),
    val otp: OtpUi = OtpUi(),
    val lock: LockState = LockState(),
    /** A call was just refused because the phone is locked (shown for a few seconds). */
    val callBlocked: Boolean = false,
    val report: ReportUi = ReportUi(),
)

class MainViewModel(
    private val repo: FocusLockRepository,
    lockState: Flow<LockState>,
    private val releaseDeviceOwner: () -> Unit,
    private val allowCleartext: Boolean,
) : ViewModel() {
    private val refreshing = MutableStateFlow(false)
    private val pair = MutableStateFlow(PairUi())
    private val otp = MutableStateFlow(OtpUi())
    private val callBlocked = MutableStateFlow(false)
    private var callBlockedJob: Job? = null
    private val report = MutableStateFlow(ReportUi())
    private var reportJob: Job? = null

    val state: StateFlow<UiState> = combine(
        repo.device, repo.snapshot, repo.pendingEvents, refreshing,
        combine(pair, otp, lockState, callBlocked, report, ::Extras),
    ) { device, snapshot, pending, isRefreshing, extras ->
        UiState(
            device, snapshot, pending, isRefreshing, extras.pair, extras.otp, extras.lock, extras.callBlocked,
            extras.report,
        )
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), UiState())

    /** Called every 15 s while the app is visible, and by pull-to-refresh / the menu. */
    suspend fun refresh() {
        refreshing.value = true
        try {
            repo.refresh()
        } finally {
            refreshing.value = false
        }
    }

    fun refreshAsync() {
        viewModelScope.launch { refresh() }
    }

    fun pair(serverUrl: String, code: String, name: String) {
        val url = PairingInput.parseServerUrl(serverUrl, allowCleartext).getOrElse {
            pair.value = PairUi(error = it.message)
            return
        }
        if (!PairingInput.isCodeComplete(code)) {
            pair.value = PairUi(error = "The pairing code has 8 characters, like ABCD-EFGH")
            return
        }
        if (!PairingInput.isValidName(name)) {
            pair.value = PairUi(error = "Give this phone a name")
            return
        }
        pair.value = PairUi(busy = true)
        viewModelScope.launch {
            try {
                repo.pair(url, PairingInput.normalizeCode(code), name)
                pair.value = PairUi()
                refresh()
            } catch (e: ApiException) {
                pair.value = PairUi(error = pairError(e))
            }
        }
    }

    fun redeem(code: String) {
        if (otp.value.busy) return
        if (!code.matches(Regex("\\d{6}"))) {
            otp.value = OtpUi(error = "Enter the 6-digit code from the dashboard")
            return
        }
        otp.value = OtpUi(busy = true)
        viewModelScope.launch {
            otp.value = try {
                repo.redeem(code)
                OtpUi(success = true)
            } catch (e: ApiException) {
                OtpUi(error = otpError(e))
            }
        }
    }

    fun showCallBlocked() {
        callBlockedJob?.cancel()
        callBlocked.value = true
        callBlockedJob = viewModelScope.launch {
            delay(CALL_BLOCKED_MS)
            callBlocked.value = false
        }
    }

    // --- monthly report ---------------------------------------------------------------------

    /** Opens the report on the current month. Allowed while locked too (Jay's Phase 7 choice). */
    fun openReport() {
        report.value = ReportUi(open = true)
        loadReport(null)
    }

    /** "YYYY-MM"; the screen only offers months between the first one and now. */
    fun showReportMonth(month: String) = loadReport(month)

    fun retryReport() = loadReport(report.value.month)

    fun closeReport() {
        reportJob?.cancel()
        report.value = ReportUi()
    }

    private fun loadReport(month: String?) {
        reportJob?.cancel()
        // Keeps the last month on screen while the next one loads.
        report.update { it.copy(month = month, loading = true, error = null) }
        reportJob = viewModelScope.launch {
            val result = try {
                Result.success(repo.report(month))
            } catch (e: ApiException) {
                Result.failure(e)
            }
            report.update { ui ->
                result.fold(
                    { ui.copy(loading = false, data = it, month = it.month) },
                    { ui.copy(loading = false, error = reportError(it as ApiException)) },
                )
            }
        }
    }

    fun clearPairError() {
        if (pair.value.error != null) pair.value = PairUi()
    }

    fun clearOtpMessage() {
        otp.update { it.copy(error = null, success = false) }
    }

    fun pairAgain() {
        viewModelScope.launch { repo.acknowledgeRevoked() }
    }

    fun forget() {
        viewModelScope.launch { repo.forget() }
    }

    /** "Remove Device Owner": only offered while the phone isn't paired (nothing to enforce). */
    fun removeDeviceOwner() {
        if (state.value.device?.pairing == null) releaseDeviceOwner()
    }

    private data class Extras(
        val pair: PairUi,
        val otp: OtpUi,
        val lock: LockState,
        val callBlocked: Boolean,
        val report: ReportUi,
    )

    class Factory(
        private val repo: FocusLockRepository,
        private val lockState: Flow<LockState>,
        private val releaseDeviceOwner: () -> Unit,
        private val allowCleartext: Boolean,
    ) : ViewModelProvider.Factory {
        @Suppress("UNCHECKED_CAST")
        override fun <T : ViewModel> create(modelClass: Class<T>): T =
            MainViewModel(repo, lockState, releaseDeviceOwner, allowCleartext) as T
    }

    private companion object {
        const val CALL_BLOCKED_MS = 10_000L
    }
}

internal fun pairError(e: ApiException): String = when (e) {
    is ApiException.Unavailable -> "Can't reach the server. Check the URL and that the phone is online."
    is ApiException.Rejected -> when (e.code) {
        "invalid_pairing_code" -> "That code is invalid or expired. Create a new one on the dashboard."
        else -> e.message ?: "Pairing failed"
    }
    is ApiException.Unauthorized -> e.message ?: "Pairing failed"
}

internal fun reportError(e: ApiException): String = when (e) {
    is ApiException.Unavailable -> "Can't reach the server. The report needs an internet connection."
    is ApiException.Unauthorized -> "This phone was unpaired from the dashboard."
    is ApiException.Rejected -> e.message ?: "Couldn't load the report"
}

internal fun otpError(e: ApiException): String = when (e) {
    is ApiException.Unavailable ->
        "No connection. The code is checked by the server, so the phone needs internet."
    is ApiException.Unauthorized -> "This phone was unpaired from the dashboard."
    is ApiException.Rejected -> {
        val left = e.extraInt("attempts_left")
        when (e.code) {
            "invalid_code" -> if (left != null) {
                "Wrong code. $left ${if (left == 1) "attempt" else "attempts"} left."
            } else "Wrong code."
            "too_many_attempts" -> "Too many wrong attempts. Request a new code on the dashboard."
            "no_active_otp" -> "No active code. Request one on the dashboard (Emergency)."
            else -> e.message ?: "Couldn't unlock"
        }
    }
}
