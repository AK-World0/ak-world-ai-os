package com.akworld.companion.voice

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import com.akworld.companion.security.SecureIdentityStore
import com.akworld.companion.security.StoredIdentity
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

enum class VoiceVisualState { IDLE, LISTENING, THINKING, SPEAKING, ERROR }

@Composable
fun VoiceExperience(identity: StoredIdentity) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val recorder = remember { PcmRecorder() }
    val api = remember { VoiceApi() }
    var state by remember { mutableStateOf(VoiceVisualState.IDLE) }
    var transcript by remember { mutableStateOf("Tap Talk to begin.") }
    var reply by remember { mutableStateOf("Ready.") }
    var error by remember { mutableStateOf("") }
    var language by remember { mutableStateOf("roman_ur") }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) runCatching { recorder.start(); state = VoiceVisualState.LISTENING }.onFailure { error = it.message.orEmpty(); state = VoiceVisualState.ERROR }
        else { error = "Microphone permission is required for a user-started voice turn."; state = VoiceVisualState.ERROR }
    }

    fun startRecording() {
        error = ""
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) permission.launch(Manifest.permission.RECORD_AUDIO)
        else runCatching { recorder.start(); state = VoiceVisualState.LISTENING }.onFailure { error = it.message.orEmpty(); state = VoiceVisualState.ERROR }
    }

    fun stopAndSend() {
        val pcm = recorder.stop()
        if (pcm.isEmpty()) { state = VoiceVisualState.IDLE; return }
        state = VoiceVisualState.THINKING
        scope.launch {
            try {
                val secret = SecureIdentityStore(context).loadSecret() ?: error("Secure device credential is unavailable.")
                val code = when(language) { "en" -> "en-US"; "hi" -> "hi-IN"; else -> "ur-IN" }
                val text = withContext(Dispatchers.IO) { api.transcribe(identity, secret, pcm, code) }
                transcript = if (text.isBlank()) "No speech detected." else text
                if (text.isBlank()) { state = VoiceVisualState.IDLE; return@launch }
                val turn = withContext(Dispatchers.IO) { api.turn(identity, secret, text, language) }
                reply = turn.text
                if (turn.audioBase64.isNotBlank()) {
                    state = VoiceVisualState.SPEAKING
                    VoicePlayer.play(context, turn.audioBase64) { state = VoiceVisualState.IDLE }
                } else state = VoiceVisualState.IDLE
            } catch (t: Throwable) { error = t.message ?: "Voice turn failed."; state = VoiceVisualState.ERROR }
        }
    }

    Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF102238)), shape = RoundedCornerShape(20.dp), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(9.dp)) {
            FemaleAvatar(state)
            Text("Executive Companion", fontWeight = FontWeight.Bold)
            Text("Private voice • Company Brain ready", color = Color(0xFF9BB0C8), style = MaterialTheme.typography.bodySmall)
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                listOf("roman_ur" to "Roman Urdu", "en" to "English", "ur" to "Urdu", "hi" to "Hindi").forEach { (key,label) ->
                    FilterChip(selected = language == key, onClick = { language = key }, label = { Text(label) })
                }
            }
            Button(onClick = { if (state == VoiceVisualState.LISTENING) stopAndSend() else startRecording() }, enabled = state !in setOf(VoiceVisualState.THINKING, VoiceVisualState.SPEAKING)) {
                Text(if (state == VoiceVisualState.LISTENING) "Stop & send" else if (state == VoiceVisualState.THINKING) "Thinking…" else if (state == VoiceVisualState.SPEAKING) "Speaking…" else "Talk")
            }
            Text("You: $transcript", style = MaterialTheme.typography.bodySmall, modifier = Modifier.fillMaxWidth())
            Text("Companion: $reply", style = MaterialTheme.typography.bodySmall, modifier = Modifier.fillMaxWidth())
            if (error.isNotBlank()) Text(error, color = Color(0xFFFFB4AB), style = MaterialTheme.typography.bodySmall)
            Text("Microphone activates only when you tap Talk. No background recording.", color = Color(0xFF7F98B2), style = MaterialTheme.typography.labelSmall)
        }
    }
}

@Composable
private fun FemaleAvatar(state: VoiceVisualState) {
    val glow = when(state) { VoiceVisualState.LISTENING -> Color(0xFF4CD59B); VoiceVisualState.THINKING -> Color(0xFF34A2FF); VoiceVisualState.SPEAKING -> Color(0xFFE29BFF); VoiceVisualState.ERROR -> Color(0xFFFF8A80); else -> Color(0xFF6A88A6) }
    Canvas(Modifier.size(108.dp).background(Brush.radialGradient(listOf(glow.copy(alpha=.23f), Color.Transparent)), RoundedCornerShape(54.dp))) {
        val c=Offset(size.width/2,size.height/2)
        drawCircle(Color(0xFF251A27), size.minDimension*.43f, c)
        drawCircle(Brush.radialGradient(listOf(Color(0xFFFFE2D3),Color(0xFFDCA78D)), center=Offset(c.x,c.y-size.height*.08f), radius=size.minDimension*.34f), size.minDimension*.29f, c)
        drawCircle(Color(0xFF27344B), size.minDimension*.035f, Offset(c.x-size.width*.09f,c.y-size.height*.04f))
        drawCircle(Color(0xFF27344B), size.minDimension*.035f, Offset(c.x+size.width*.09f,c.y-size.height*.04f))
        val mouth = if(state==VoiceVisualState.SPEAKING) size.minDimension*.055f else size.minDimension*.025f
        drawCircle(Color(0xFFB85D70), mouth, Offset(c.x,c.y+size.height*.13f))
    }
}
