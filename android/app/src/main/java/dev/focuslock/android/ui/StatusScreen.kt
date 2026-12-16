package dev.focuslock.android.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.focuslock.android.core.Format
import dev.focuslock.android.core.Labels
import dev.focuslock.android.data.SyncSnapshot
import dev.focuslock.android.data.api.StatusOut
import dev.focuslock.android.ui.theme.Amber500
import java.time.Duration
import java.time.Instant
import java.time.ZoneId

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun StatusScreen(
    snapshot: SyncSnapshot,
    pendingEvents: Int,
    refreshing: Boolean,
    otp: OtpUi,
    deviceName: String,
    serverUrl: String,
    debug: Boolean,
    now: Instant,
    onRefresh: () -> Unit,
    onRedeem: (String) -> Unit,
    onOtpEdited: () -> Unit,
    onForget: () -> Unit,
) {
    var menu by remember { mutableStateOf(false) }
    val zone = Format.zoneOrDefault(snapshot.settings?.values?.timezone)
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("FocusLock") },
                actions = {
                    TextButton(onClick = { menu = true }) { Text("⋮", fontSize = 20.sp) }
                    DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                        DropdownMenuItem(text = { Text("Refresh") }, onClick = { menu = false; onRefresh() })
                        DropdownMenuItem(
                            text = { Text("$deviceName\n$serverUrl", style = MaterialTheme.typography.bodySmall) },
                            onClick = { menu = false },
                            enabled = false,
                        )
                        if (debug) {
                            DropdownMenuItem(
                                text = { Text("Forget pairing (debug)") },
                                onClick = { menu = false; onForget() },
                            )
                        }
                    }
                },
            )
        },
    ) { padding ->
        PullToRefreshBox(
            isRefreshing = refreshing,
            onRefresh = onRefresh,
            modifier = Modifier.fillMaxSize().padding(padding),
        ) {
            Column(
                Modifier
                    .fillMaxSize()
                    .verticalScroll(rememberScrollState())
                    .padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                val status = snapshot.status
                if (snapshot.offline) {
                    val since = snapshot.statusAt?.let {
                        " — showing status from ${Format.time(it, zone)} (${Format.ago(it, now)})"
                    } ?: ""
                    Banner("⚠️ Can't reach the server$since.", Amber500.copy(alpha = 0.2f),
                        Modifier.testTag("offline-banner"))
                }
                if (status == null) {
                    Box(Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
                        if (snapshot.offline) Text(snapshot.lastError ?: "Offline")
                        else CircularProgressIndicator()
                    }
                } else {
                    Banner(
                        "Preview: this version shows the lock state but doesn't lock the phone yet.",
                        MaterialTheme.colorScheme.surfaceVariant,
                    )
                    LockCard(status, snapshot, zone, now, otp.success)
                    ProgressCard(status)
                    if (status.lock.locked) OtpCard(otp, onRedeem, onOtpEdited)
                }
                SyncFooter(snapshot, pendingEvents, zone)
            }
        }
    }
}

@Composable
private fun LockCard(status: StatusOut, snapshot: SyncSnapshot, zone: ZoneId, now: Instant, codeAccepted: Boolean) {
    val locked = status.lock.locked
    SectionCard(title = null) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(if (locked) "🔒" else "🔓", fontSize = 40.sp)
            Column(Modifier.weight(1f)) {
                Text(
                    Labels.lockReason(status.lock.reason),
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.testTag("lock-reason"),
                )
                Text(
                    "Study day ${Format.date(status.day.studyDate)} · resets ${Format.time(status.day.endsAt, zone)}",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            AssistChip(onClick = {}, label = { Text(Labels.dayStatus(status.day.status)) })
        }
        val until = status.lock.unlockedUntil
        if (status.lock.reason == "EMERGENCY_UNLOCK" && until != null) {
            val left = Duration.between(snapshot.clock.now(now), until)
            Text(
                (if (codeAccepted) "Code accepted. " else "") +
                    "Relocks at ${Format.time(until, zone)} (in ${Format.countdown(left)}). The study time is still owed.",
                style = MaterialTheme.typography.bodyMedium,
                modifier = Modifier.testTag("emergency-countdown"),
            )
        }
        status.day.startedAt?.let {
            val auto = if (status.day.startSource == "AUTO") " (auto-start)" else ""
            Text("Started at ${Format.time(it, zone)}$auto", style = MaterialTheme.typography.bodySmall)
        }
        if (status.day.status == "PENDING") {
            Text(
                "Starts automatically at ${Format.time(status.day.autoStartAt, zone)}, or when you press " +
                    "Start Day on the dashboard.",
                style = MaterialTheme.typography.bodySmall,
            )
        }
        if (status.finalizing) {
            Text(
                "Yesterday is still accepting late minutes from the Mac; it closes in a few minutes.",
                style = MaterialTheme.typography.bodySmall,
            )
        }
    }
}

@Composable
private fun ProgressCard(status: StatusOut) {
    val p = status.progress
    SectionCard(title = "Progress") {
        if (p.debt.required > 0) {
            MinutesBar("Yesterday's debt", p.debt.done, p.debt.required, Amber500, "Paid first, before today's target.")
        }
        MinutesBar("Today's target", p.target.done, p.target.required, MaterialTheme.colorScheme.primary)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Stat("Verified", Format.minutes(p.verified))
            Stat("Required", Format.minutes(p.required))
            Stat("Remaining", Format.minutes(p.remaining))
        }
        if (status.day.status == "MET") {
            Text("Target met 🎉 Extra minutes are kept for stats only.", style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
private fun OtpCard(otp: OtpUi, onRedeem: (String) -> Unit, onEdited: () -> Unit) {
    var code by rememberSaveable { mutableStateOf("") }
    SectionCard(title = "Emergency code") {
        Text(
            "Request a code on the dashboard (Emergency) with a reason, then type it here.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        OutlinedTextField(
            value = code,
            onValueChange = { v -> code = v.filter(Char::isDigit).take(6); onEdited() },
            label = { Text("6-digit code") },
            singleLine = true,
            textStyle = MaterialTheme.typography.headlineSmall.copy(textAlign = TextAlign.Center, letterSpacing = 6.sp),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword, imeAction = ImeAction.Done),
            keyboardActions = KeyboardActions(onDone = { if (code.length == 6) onRedeem(code) }),
            isError = otp.error != null,
            modifier = Modifier.fillMaxWidth().testTag("otp-field"),
        )
        if (otp.error != null) {
            Text(otp.error, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium,
                modifier = Modifier.testTag("otp-error"))
        }
        Button(
            onClick = { onRedeem(code) },
            enabled = code.length == 6 && !otp.busy,
            modifier = Modifier.fillMaxWidth(),
        ) {
            if (otp.busy) CircularProgressIndicator(Modifier.padding(end = 8.dp).size(16.dp), strokeWidth = 2.dp)
            Text(if (otp.busy) "Checking…" else "Unlock")
        }
    }
}

@Composable
private fun SyncFooter(snapshot: SyncSnapshot, pendingEvents: Int, zone: ZoneId) {
    val parts = buildList {
        snapshot.lastContactAt?.let { add("Synced ${Format.time(it, zone)}") } ?: add("Not synced yet")
        if (pendingEvents > 0) add("$pendingEvents queued ${if (pendingEvents == 1) "event" else "events"}")
    }
    Text(
        parts.joinToString(" · "),
        style = MaterialTheme.typography.bodySmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
        textAlign = TextAlign.Center,
        modifier = Modifier.fillMaxWidth().testTag("sync-footer"),
    )
}
