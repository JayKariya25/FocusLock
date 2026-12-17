package dev.focuslock.android.ui

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import dev.focuslock.android.data.api.StatusOut
import dev.focuslock.android.lock.LockDecision
import dev.focuslock.android.lock.LockState

/** Is the lock screen showing "locked"? Follows the enforcer, or the backend until it has run. */
internal fun showsLocked(lock: LockState, status: StatusOut): Boolean = when (lock.decision) {
    LockDecision.Locked -> true
    LockDecision.Unlocked, LockDecision.Failsafe -> false
    LockDecision.Off -> status.lock.locked
}

/** Locked on the phone's own prediction (emergency window over / auto-start), not yet confirmed. */
internal fun predictedLockLabel(lock: LockState, status: StatusOut): String? =
    if (lock.decision == LockDecision.Locked && !status.lock.locked) {
        if (status.lock.reason == "EMERGENCY_UNLOCK") "Locked again: the emergency window is over"
        else "Locked: the day started automatically"
    } else null

/** The apps Lock Task Mode allows: the phone app and the payment app chosen on the dashboard. */
@Composable
fun LockedAppsCard(paymentPackage: String?) {
    val context = LocalContext.current
    val payment = remember(paymentPackage) { paymentPackage?.let { appLabel(context, it)?.let { l -> it to l } } }
    SectionCard(title = "Allowed while locked") {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilledTonalButton(
                onClick = { context.launch(Intent(Intent.ACTION_DIAL)) },
                modifier = Modifier.weight(1f).testTag("open-dialer"),
            ) { Text("📞 Phone") }
            if (payment != null) {
                FilledTonalButton(
                    onClick = { context.packageManager.getLaunchIntentForPackage(payment.first)?.let(context::launch) },
                    modifier = Modifier.weight(1f).testTag("open-payment"),
                ) { Text("💳 ${payment.second}", maxLines = 1) }
            }
        }
        val paymentNote = when {
            paymentPackage == null -> " No payment app is set (dashboard → Settings)."
            payment == null -> " The payment app set on the dashboard isn't installed."
            else -> ""
        }
        Text(
            "Emergency numbers like 112 always work.$paymentNote",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

/** Shown only while the phone isn't paired, so it can't be used to escape a lock. */
@Composable
fun RemoveDeviceOwnerButton(onConfirm: () -> Unit) {
    var asking by rememberSaveable { mutableStateOf(false) }
    TextButton(onClick = { asking = true }, modifier = Modifier.testTag("remove-owner")) {
        Text("Remove Device Owner…")
    }
    if (asking) {
        AlertDialog(
            onDismissRequest = { asking = false },
            title = { Text("Remove Device Owner?") },
            text = {
                Text(
                    "FocusLock will no longer be able to lock this phone, and you can uninstall it " +
                        "from Settings → Apps. Setting it up again needs adb (see the README).",
                )
            },
            confirmButton = {
                TextButton(onClick = { asking = false; onConfirm() }) { Text("Remove") }
            },
            dismissButton = { TextButton(onClick = { asking = false }) { Text("Cancel") } },
        )
    }
}

private fun appLabel(context: Context, pkg: String): String? = try {
    val pm = context.packageManager
    pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0)).toString()
} catch (_: PackageManager.NameNotFoundException) {
    null
}

private fun Context.launch(intent: Intent) {
    try {
        startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    } catch (_: ActivityNotFoundException) {
    } catch (_: SecurityException) {
    }
}
