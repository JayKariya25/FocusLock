package dev.focuslock.android.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.input.InputTransformation
import androidx.compose.foundation.text.input.OutputTransformation
import androidx.compose.foundation.text.input.TextFieldLineLimits
import androidx.compose.foundation.text.input.allCaps
import androidx.compose.foundation.text.input.insert
import androidx.compose.foundation.text.input.maxLengthTrim
import androidx.compose.foundation.text.input.rememberTextFieldState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.snapshotFlow
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.intl.Locale
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.flow.drop
import dev.focuslock.android.core.PairingInput

@Composable
fun PairScreen(
    defaultUrl: String,
    defaultName: String,
    ui: PairUi,
    onEdited: () -> Unit = {},
    onRemoveOwner: (() -> Unit)? = null,
    onPair: (url: String, code: String, name: String) -> Unit,
) {
    var url by rememberSaveable { mutableStateOf(defaultUrl) }
    val codeState = rememberTextFieldState()
    val code = codeState.text.toString()
    LaunchedEffect(codeState) {
        snapshotFlow { codeState.text.toString() }.drop(1).collect { onEdited() }
    }
    var name by rememberSaveable { mutableStateOf(defaultName) }
    val ready = url.isNotBlank() && PairingInput.isCodeComplete(code) && name.isNotBlank() && !ui.busy

    Column(
        Modifier
            .fillMaxSize()
            .safeDrawingPadding()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Text("🔒 FocusLock", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
        Text(
            "Pair this phone with your account. On the dashboard open Devices → Pair a Phone " +
                "and type the code shown there.",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        OutlinedTextField(
            value = url,
            onValueChange = { url = it.trim(); onEdited() },
            label = { Text("Server URL") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Next),
            modifier = Modifier.fillMaxWidth().testTag("server-url"),
        )
        // English casing on purpose: codes are A–Z/0–9 (a Turkish locale would turn "i" into "İ").
        // State-based field: the transformations cooperate with the keyboard, so fast typing
        // never drops characters (rewriting the text in onValueChange did).
        OutlinedTextField(
            state = codeState,
            inputTransformation = InputTransformation.maxLengthTrim(9).allCaps(Locale("en")),
            outputTransformation = PairingCodeDash,
            label = { Text("Pairing code") },
            placeholder = { Text("ABCD-EFGH") },
            lineLimits = TextFieldLineLimits.SingleLine,
            keyboardOptions = KeyboardOptions(
                capitalization = KeyboardCapitalization.Characters,
                keyboardType = KeyboardType.Ascii,
                autoCorrectEnabled = false,
                imeAction = ImeAction.Next,
            ),
            modifier = Modifier.fillMaxWidth().testTag("pairing-code"),
        )
        OutlinedTextField(
            value = name,
            onValueChange = { name = it.take(100); onEdited() },
            label = { Text("Phone name") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth().testTag("device-name"),
        )
        if (ui.error != null) {
            Text(ui.error, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium)
        }
        Button(
            onClick = { onPair(url, code, name) },
            enabled = ready,
            modifier = Modifier.fillMaxWidth(),
        ) {
            if (ui.busy) CircularProgressIndicator(Modifier.padding(end = 8.dp).size(16.dp), strokeWidth = 2.dp)
            Text(if (ui.busy) "Pairing…" else "Pair phone")
        }
        Text(
            "The app stores only a device token (encrypted with an Android Keystore key), the " +
                "server URL, and the last status it received.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        if (onRemoveOwner != null) RemoveDeviceOwnerButton(onRemoveOwner)
    }
}

/** Shows "ABCDEFGH" as "ABCD-EFGH". Display only: the typed text is unchanged. */
private val PairingCodeDash = OutputTransformation {
    if (length > 4 && !asCharSequence().contains('-')) insert(4, "-")
}

@Composable
fun RevokedScreen(onPairAgain: () -> Unit, onRemoveOwner: (() -> Unit)? = null) {
    Column(
        Modifier.fillMaxSize().safeDrawingPadding().padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Text("This phone was unpaired", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Text(
            "The dashboard revoked this phone's access. Pair it again with a new code from " +
                "Devices → Pair a Phone.",
            style = MaterialTheme.typography.bodyMedium,
        )
        Button(onClick = onPairAgain, modifier = Modifier.fillMaxWidth()) { Text("Pair again") }
        if (onRemoveOwner != null) {
            Text(
                "The phone is unlocked. To take FocusLock off it completely, remove its Device " +
                    "Owner role, then uninstall it from Settings → Apps.",
                style = MaterialTheme.typography.bodyMedium,
            )
            RemoveDeviceOwnerButton(onRemoveOwner)
        }
    }
}
