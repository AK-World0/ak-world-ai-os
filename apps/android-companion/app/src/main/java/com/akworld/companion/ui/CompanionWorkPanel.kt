package com.akworld.companion.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.akworld.companion.network.CompanionWorkApi
import com.akworld.companion.security.SecureIdentityStore
import com.akworld.companion.security.StoredIdentity
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.UUID

private data class WorkConfirmation(val message: String, val run: suspend () -> Unit)

@Composable
fun CompanionWorkPanel(identity: StoredIdentity) {
    val context = LocalContext.current
    val client = remember { CompanionWorkApi() }
    // Changing the paired identity discards all UI state and pending confirmations.
    androidx.compose.runtime.key(identity.deviceId, identity.apiBaseUrl) {
        val scope = rememberCoroutineScope()
        var reminders by remember { mutableStateOf(emptyList<JSONObject>()) }
        var plans by remember { mutableStateOf(emptyList<JSONObject>()) }
        var report by remember { mutableStateOf("Refresh to read saved work and reminders.") }
        var busy by remember { mutableStateOf(false) }
        var title by remember { mutableStateOf("") }
        var minutes by remember { mutableStateOf("30") }
        var editing by remember { mutableStateOf("") }
        var confirmation by remember { mutableStateOf<WorkConfirmation?>(null) }
        var retryKey by remember { mutableStateOf("") }
        var retryFingerprint by remember { mutableStateOf("") }
        var retryDue by remember { mutableStateOf("") }

        fun secret(): String = SecureIdentityStore(context).loadSecret()
            ?: throw IllegalStateException("Secure pairing is missing")
        suspend fun refresh() {
            // Independent errors: plan permissions do not hide a valid reminder list.
            val warnings = mutableListOf<String>()
            try { reminders = withContext(Dispatchers.IO) { client.reminders(identity, secret()) } }
            catch (failure: Exception) {
                if (failure is CancellationException) throw failure
                reminders = emptyList(); warnings += "Reminders: ${failure.message}"
            }
            try { plans = withContext(Dispatchers.IO) { client.plans(identity, secret()) } }
            catch (failure: Exception) {
                if (failure is CancellationException) throw failure
                plans = emptyList(); warnings += "Work plans: ${failure.message}"
            }
            report = if (warnings.isEmpty()) "Latest saved backend records. Refresh for updates." else warnings.joinToString("\n")
        }
        fun execute(action: suspend () -> Unit) {
            if (busy) return
            busy = true
            scope.launch {
                try { action(); refresh() }
                catch (failure: Exception) {
                    if (failure is CancellationException) throw failure
                    report = "Request not confirmed: ${failure.message}. Refresh before retrying."
                } finally { busy = false }
            }
        }
        LaunchedEffect(identity.deviceId, identity.apiBaseUrl) { refresh() }

        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Work and reminders")
                Text("Your saved company reviews and reminders, using the existing paired owner account.")
                Button(enabled = !busy, onClick = { execute {} }) { Text("Refresh saved work") }
                Text(report)
                OutlinedTextField(value = title, onValueChange = { title = it.take(220) }, enabled = !busy,
                    label = { Text("Reminder / your task") }, modifier = Modifier.fillMaxWidth())
                OutlinedTextField(value = minutes, onValueChange = { minutes = it.filter(Char::isDigit).take(6) },
                    enabled = !busy, label = { Text("Remind me in minutes (1–527040)") }, modifier = Modifier.fillMaxWidth())
                Button(enabled = !busy && title.isNotBlank() && (minutes.toLongOrNull() ?: 0L) in 1L..527040L, onClick = {
                    val text = title.trim()
                    val duration = minutes.toLongOrNull() ?: return@Button
                    val zone = ZoneId.systemDefault().id
                    val fingerprint = "$text|$duration|$zone|$editing"
                    if (retryFingerprint != fingerprint) {
                        retryFingerprint = fingerprint
                        retryKey = UUID.randomUUID().toString()
                        retryDue = Instant.now().plusSeconds(duration * 60).toString()
                    }
                    val due = retryDue; val key = retryKey; val editId = editing
                    val shown = DateTimeFormatter.ofPattern("dd MMM yyyy HH:mm z").format(Instant.parse(due).atZone(ZoneId.of(zone)))
                    confirmation = WorkConfirmation("${if (editId.isBlank()) "Create" else "Reschedule"} reminder: $text\n$shown\nThis schedules a notification; it does not execute or finish the task.") {
                        withContext(Dispatchers.IO) {
                            if (editId.isBlank()) client.createReminder(identity, secret(), text, due, zone, key)
                            else client.editReminder(identity, secret(), editId, text, due, zone)
                        }
                        title = ""; editing = ""; retryFingerprint = ""
                    }
                }) { Text(if (editing.isBlank()) "Review new reminder" else "Review reminder change") }
                if (editing.isNotBlank()) TextButton(enabled = !busy, onClick = { editing = ""; title = ""; retryFingerprint = "" }) { Text("Discard edit") }
                reminders.take(20).forEach { item ->
                    val id = item.optString("id")
                    val label = item.optString("title")
                    Text(label)
                    Text("Due: ${item.optString("due_at")} · ${item.optString("timezone")}")
                    Text("Reminder: ${item.optString("status")} · Your task: ${item.optString("task_status")}")
                    Text(if (item.optBoolean("delivery_confirmed")) "Device delivery confirmed" else "Device delivery not confirmed")
                    if (item.optBoolean("can_edit")) TextButton(enabled = !busy, onClick = { editing = id; title = label; retryFingerprint = "" }) { Text("Reschedule / edit") }
                    if (item.optBoolean("can_cancel")) TextButton(enabled = !busy, onClick = {
                        confirmation = WorkConfirmation("Cancel pending reminder: $label?") {
                            withContext(Dispatchers.IO) { client.reminderAction(identity, secret(), id, "cancel") }
                        }
                    }) { Text("Cancel pending reminder") }
                    if (!item.isNull("notification_id") && !item.optBoolean("owner_acknowledged")) TextButton(enabled = !busy, onClick = {
                        execute { withContext(Dispatchers.IO) { client.reminderAction(identity, secret(), id, "acknowledge") } }
                    }) { Text("I have seen this reminder") }
                    if (item.optString("task_status") != "done") TextButton(enabled = !busy, onClick = {
                        confirmation = WorkConfirmation("Confirm you have completed your task: $label? This is your confirmation, not proof of agent execution.") {
                            withContext(Dispatchers.IO) { client.reminderAction(identity, secret(), id, "complete") }
                        }
                    }) { Text("Mark my task done") }
                }
                Text("Company review plans")
                plans.take(10).forEach { plan ->
                    Text("${plan.optString("objective")} · ${plan.optString("status")}")
                    val steps = plan.optJSONArray("steps")
                    if (steps != null) for (i in 0 until steps.length()) {
                        val step = steps.optJSONObject(i) ?: continue
                        Text("${step.optString("agent_name", step.optString("review_type"))}: ${step.optString("status")} · ${step.optString("execution_mode")}")
                        if (!step.optBoolean("output_blocked")) {
                            val analysis = step.optString("analysis")
                            if (analysis.isNotBlank()) Text(analysis.take(2000))
                        }
                    }
                    if (plan.optString("status") in listOf("queued", "running", "pending", "partial", "cancelling")) TextButton(enabled = !busy, onClick = {
                        confirmation = WorkConfirmation("Stop remaining work in this plan? An already running provider call may finish.") {
                            withContext(Dispatchers.IO) { client.cancelPlan(identity, secret(), plan.getString("id")) }
                        }
                    }) { Text("Cancel remaining plan work") }
                }
            }
        }
        confirmation?.let { pending ->
            AlertDialog(onDismissRequest = { confirmation = null }, title = { Text("Confirm work action") },
                text = { Text(pending.message) },
                confirmButton = { TextButton(enabled = !busy, onClick = { confirmation = null; execute(pending.run) }) { Text("Confirm") } },
                dismissButton = { TextButton(onClick = { confirmation = null }) { Text("Cancel") } })
        }
    }
}
