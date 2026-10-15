package com.akworld.companion.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.platform.LocalContext
import com.akworld.companion.network.RemoteWindowsApi
import com.akworld.companion.network.RemoteWindowsDevice
import com.akworld.companion.network.RemoteWindowsHistory
import com.akworld.companion.security.SecureIdentityStore
import com.akworld.companion.security.StoredIdentity
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.UUID

@Composable
fun RemoteWindowsPanel(identity: StoredIdentity) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val client = remember { RemoteWindowsApi() }
    var devices by remember { mutableStateOf(emptyList<RemoteWindowsDevice>()) }
    var selected by remember { mutableStateOf("") }
    var report by remember { mutableStateOf("No remote action requested.") }
    var busy by remember { mutableStateOf(false) }
    var activeReceipt by remember { mutableStateOf("") }
    var history by remember { mutableStateOf(emptyList<RemoteWindowsHistory>()) }
    var noteTitle by remember { mutableStateOf("AK World Note.txt") }
    var noteText by remember { mutableStateOf("") }
    val apps = listOf("notepad", "calculator", "explorer", "paint", "browser")

    suspend fun secret(): String = SecureIdentityStore(context).loadSecret()
        ?: throw IllegalStateException("Secure pairing is missing")

    suspend fun refreshTargets() {
        val found = withContext(Dispatchers.IO) { client.targets(identity, secret()) }
        devices = found
        history = withContext(Dispatchers.IO) { client.history(identity, secret()) }
        if (found.none { it.id == selected }) selected = found.firstOrNull()?.id.orEmpty()
    }

    LaunchedEffect(identity.deviceId) {
        try { refreshTargets() }
        catch (failure: Exception) { report = "PC listing unavailable: ${failure.message}" }
    }

    LaunchedEffect(activeReceipt) {
        if (activeReceipt.isBlank()) return@LaunchedEffect
        val id = activeReceipt
        repeat(16) {
            delay(1500)
            try {
                val result = withContext(Dispatchers.IO) { client.status(identity, secret(), id) }
                report = "Windows command: ${result.status}" +
                    if (result.verified) " · Verified on PC" else if (result.error.isNotBlank()) " · ${result.error}" else " · Awaiting verification"
                if (result.status in listOf("completed", "failed", "blocked", "expired", "verification_failed", "cancelled")) {
                    activeReceipt = ""
                    return@LaunchedEffect
                }
            } catch (failure: Exception) {
                report = "Result cannot be verified: ${failure.message}"
                activeReceipt = ""
                return@LaunchedEffect
            }
        }
        activeReceipt = ""
        report += " · Polling stopped, refresh to check again."
    }

    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Windows Remote Control")
            Text("Owner-authorized app launch and new desktop notes only; no unattended shell, deletion or hidden control.")
            Button(enabled = !busy, onClick = {
                scope.launch {
                    try { refreshTargets() }
                    catch (failure: Exception) { report = failure.message ?: "PC lookup failed" }
                }
            }) { Text("Refresh paired PCs") }
            devices.forEach { device ->
                Button(
                    onClick = { selected = device.id },
                    enabled = !busy,
                    modifier = Modifier.fillMaxWidth(),
                ) { Text((if (device.id == selected) "✓ " else "") + device.name +
                    if (device.online) " · Online" else " · Offline") }
            }
            if (devices.isEmpty()) Text("No owner-linked Windows PC with app-launch permission.")
            if (selected.isNotBlank()) {
                Row(horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                    apps.take(3).forEach { app ->
                        Button(enabled = !busy, onClick = {
                            busy = true
                            scope.launch {
                                try {
                                    val result = withContext(Dispatchers.IO) {
                                        client.launch(identity, secret(), selected, app, UUID.randomUUID().toString().replace("-", ""))
                                    }
                                    activeReceipt = result.id
                                    report = "Requested $app · ${result.status}. Not yet confirmed on PC."
                                } catch (failure: Exception) {
                                    report = "Request failed: ${failure.message}"
                                } finally { busy = false }
                            }
                        }) { Text(app) }
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(5.dp)) {
                    apps.drop(3).forEach { app ->
                        Button(enabled = !busy, onClick = {
                            busy = true
                            scope.launch {
                                try {
                                    val result = withContext(Dispatchers.IO) {
                                        client.launch(identity, secret(), selected, app, UUID.randomUUID().toString().replace("-", ""))
                                    }
                                    activeReceipt = result.id
                                    report = "Requested $app · ${result.status}. Not yet confirmed on PC."
                                } catch (failure: Exception) { report = "Request failed: ${failure.message}" }
                                finally { busy = false }
                            }
                        }) { Text(app) }
                    }
                }
            }
            if (selected.isNotBlank()) {
                OutlinedTextField(
                    value = noteTitle,
                    onValueChange = { noteTitle = it.take(50) },
                    label = { Text("New note filename (.txt)") },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                )
                OutlinedTextField(
                    value = noteText,
                    onValueChange = { noteText = it.take(1600) },
                    label = { Text("Note content") },
                    modifier = Modifier.fillMaxWidth(),
                    maxLines = 4,
                )
                Button(
                    enabled = !busy && noteText.isNotBlank() &&
                        Regex("^[A-Za-z0-9][A-Za-z0-9 _-]{0,45}\\.txt$").matches(noteTitle),
                    onClick = {
                        busy = true
                        scope.launch {
                            try {
                                val receipt = withContext(Dispatchers.IO) {
                                    client.createNote(identity, secret(), selected, noteTitle, noteText,
                                        UUID.randomUUID().toString().replace("-", ""))
                                }
                                activeReceipt = receipt.id
                                report = "Desktop note requested · ${receipt.status}. Awaiting Windows verification."
                            } catch (failure: Exception) {
                                report = "Note request not confirmed: ${failure.message}"
                            } finally { busy = false }
                        }
                    },
                ) { Text("Create new note on Windows Desktop") }
            }
            Text(report)
            Text("Recent requests (this phone)")
            Button(enabled = !busy, onClick = {
                scope.launch {
                    try { history = withContext(Dispatchers.IO) { client.history(identity, secret()) } }
                    catch (failure: Exception) { report = "History unavailable: ${failure.message}" }
                }
            }) { Text("Refresh request history") }
            history.take(10).forEach { item ->
                Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Text("${item.action}: ${item.status}" + if (item.verified) " · Verified" else " · Not verified")
                    if (item.canCancel) Button(enabled = !busy, onClick = {
                        busy = true
                        scope.launch {
                            try {
                                val result = withContext(Dispatchers.IO) { client.cancel(identity, secret(), item.id) }
                                report = "Request ${result.status}"
                                history = withContext(Dispatchers.IO) { client.history(identity, secret()) }
                            } catch (failure: Exception) { report = "Cannot cancel: ${failure.message}" }
                            finally { busy = false }
                        }
                    }) { Text("Cancel pending request") }
                }
            }
        }
    }
}
