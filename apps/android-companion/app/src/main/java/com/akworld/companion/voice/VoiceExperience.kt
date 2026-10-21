package com.akworld.companion.voice

import android.content.Context
import android.content.ContextWrapper
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.LifecycleOwner
import androidx.compose.material3.Button
import androidx.compose.runtime.key
import com.akworld.companion.network.CompanionWorkApi
import kotlinx.coroutines.Job
import java.util.concurrent.atomic.AtomicLong
import java.util.concurrent.atomic.AtomicReference
import androidx.compose.material3.FilterChip
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import com.akworld.companion.R
import com.akworld.companion.security.SecureIdentityStore
import com.akworld.companion.security.StoredIdentity
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.withContext

enum class VoiceVisualState { IDLE, LISTENING, THINKING, SPEAKING, ERROR }

private val workStopScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
private fun lifecycleFor(context: Context): Lifecycle? {
    var current = context
    repeat(12) {
        if (current is LifecycleOwner) return (current as LifecycleOwner).lifecycle
        if (current !is ContextWrapper) return null
        val next = (current as ContextWrapper).baseContext
        if (next === current) return null
        current = next
    }
    return null
}

@Composable
fun VoiceExperience(identity: StoredIdentity) {
    key(identity.deviceId, identity.tenantId, identity.apiBaseUrl) { VoiceExperienceSession(identity) }
}

@Composable
private fun VoiceExperienceSession(identity: StoredIdentity) {
    val context = LocalContext.current
    val recorder = remember { PcmRecorder() }
    val api = remember { VoiceApi() }
    val streaming = remember { VoiceStreamingApi() }
    var streamCapabilities by remember { mutableStateOf(VoiceStreamCapabilities(false, false, false)) }
    val workApi = remember { CompanionWorkApi() }
    val captureLock = remember { Mutex() }
    val workCommandLock = remember { Mutex() }
    val lifecycle = remember(context) { lifecycleFor(context) }
    var foreground by remember { mutableStateOf(lifecycle?.currentState?.isAtLeast(Lifecycle.State.STARTED) == true) }
    var voiceEnabled by remember { mutableStateOf(false) }
    var voiceEpoch by remember { mutableStateOf(0) }
    var work by remember { mutableStateOf<VoiceWorkCoordinator?>(null) }
    var workStatus by remember { mutableStateOf("No voice work requested.") }

    var state by remember { mutableStateOf(VoiceVisualState.IDLE) }
    var reply by remember { mutableStateOf("") }
    var error by remember { mutableStateOf("") }
    var preferredLanguage by remember { mutableStateOf("roman_ur") }
    var assistantName by remember { mutableStateOf("Executive Companion") }
    var wakeName by remember { mutableStateOf("Astra") }
    var avatarScalePercent by remember { mutableStateOf(100) }
    val avatarPreferences = remember(identity.deviceId, identity.tenantId) {
        context.getSharedPreferences("companion-avatar-${identity.tenantId}-${identity.deviceId}", Context.MODE_PRIVATE)
    }
    var avatarFamily by remember { mutableStateOf(avatarPreferences.getString("family", "female") ?: "female") }
    var movementLevel by remember { mutableStateOf("normal") }
    var conversationActiveUntil by remember { mutableStateOf(0L) }
    var micGranted by remember {
        mutableStateOf(
            ContextCompat.checkSelfPermission(
                context,
                Manifest.permission.RECORD_AUDIO,
            ) == PackageManager.PERMISSION_GRANTED,
        )
    }

    fun stopVoiceWork() {
        voiceEpoch++; voiceEnabled = false; conversationActiveUntil = 0L
        recorder.cancel(); streaming.cancelAll(); VoicePlayer.stop()
        val coordinator = work
        val ticket = coordinator?.revoke()
        if (coordinator != null && ticket != null) workStopScope.launch { coordinator.confirmStop(ticket) }
        workStatus = coordinator?.status ?: "Local voice stopped."
        state = VoiceVisualState.IDLE
    }

    val permission = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        micGranted = granted
        if (!granted) {
            stopVoiceWork()
            state = VoiceVisualState.ERROR
            error = "Microphone permission is required for live conversation."
        }
    }

    LaunchedEffect(voiceEnabled) {
        if (voiceEnabled && !micGranted) permission.launch(Manifest.permission.RECORD_AUDIO)
    }

    DisposableEffect(lifecycle) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_START) foreground = true
            if (event == Lifecycle.Event.ON_STOP) { foreground = false; stopVoiceWork() }
        }
        lifecycle?.addObserver(observer)
        onDispose { lifecycle?.removeObserver(observer); stopVoiceWork() }
    }
    LaunchedEffect(work, foreground, voiceEnabled) {
        val coordinator = work ?: return@LaunchedEffect
        if (!foreground) { workStatus = coordinator.status; return@LaunchedEffect }
        while (isActive) {
            workStatus = coordinator.status
            delay(500)
        }
    }
    LaunchedEffect(work, foreground, voiceEnabled) {
        val coordinator = work ?: return@LaunchedEffect
        if (!foreground || !voiceEnabled) return@LaunchedEffect
        while (isActive) {
            delay(15000)
            withContext(Dispatchers.IO) { coordinator.heartbeat() }
        }
    }
    LaunchedEffect(work, foreground, voiceEnabled) {
        val coordinator = work ?: return@LaunchedEffect
        if (!foreground || !voiceEnabled) return@LaunchedEffect
        while (isActive) {
            delay(10000)
            try { withContext(Dispatchers.IO) { coordinator.poll() } }
            catch (cancelled: CancellationException) { throw cancelled }
            catch (_: Exception) { workStatus = "Work status could not be verified. Refresh saved plans." }
        }
    }
    LaunchedEffect(identity.deviceId, micGranted, foreground, voiceEnabled, voiceEpoch) {
        if (!micGranted || !foreground || !voiceEnabled) return@LaunchedEffect
        val generation = voiceEpoch
        fun valid() = isActive && foreground && voiceEnabled && voiceEpoch == generation
        val initialSecret = SecureIdentityStore(context).loadSecret()
        if (initialSecret == null) { error = "Secure device credential is unavailable."; return@LaunchedEffect }
        val coordinator = work ?: VoiceWorkCoordinator(workApi.voiceTransport(identity, initialSecret)).also { work = it }
        coordinator.resume()
        try {
            val profile = withContext(Dispatchers.IO) { api.profile(identity, initialSecret) }
            val capabilities = withContext(Dispatchers.IO) { api.capabilities(identity, initialSecret) }
            if (capabilities.enabled && !capabilities.asr) throw SpeechAuthorizationException()
            streamCapabilities = capabilities
            if (!valid()) return@LaunchedEffect
            assistantName = profile.assistantName; wakeName = profile.wakeName
            preferredLanguage = profile.preferredLanguage; avatarScalePercent = profile.avatarScale
            movementLevel = profile.movementLevel
            if (!avatarPreferences.contains("family")) avatarFamily = if (profile.avatarId.contains("_male_")) "male" else "female"
        } catch (cancelled: CancellationException) { throw cancelled }
        catch (_: SpeechAuthorizationException) { stopVoiceWork(); error = "Enable microphone access for this paired phone in the owner dashboard, then resume voice."; state = VoiceVisualState.ERROR; return@LaunchedEffect }
        catch (_: Exception) { error = "Voice profile unavailable. Resume voice to retry."; state = VoiceVisualState.ERROR; return@LaunchedEffect }
        val replyGeneration = AtomicLong()
        val activeReply = AtomicReference<Job?>()
        fun interruptReply() {
            replyGeneration.incrementAndGet()
            activeReply.getAndSet(null)?.cancel()
            streaming.cancelPlayback(); VoicePlayer.stop()
        }
        try {
        while (valid()) {
            try {
                error = ""
                if (activeReply.get()?.isActive != true) state = VoiceVisualState.LISTENING
                if (!streamCapabilities.tts && activeReply.get()?.isActive == true) { delay(50); continue }
                val primaryCode = speechCode(preferredLanguage)
                val text = captureLock.withLock {
                    withContext(Dispatchers.IO) {
                        if (!valid()) throw CancellationException()
                        if (streamCapabilities.asr) {
                            streaming.recognize(recorder, identity, initialSecret, primaryCode, { valid() }, { interruptReply(); state = VoiceVisualState.LISTENING })
                        } else {
                            val pcm = recorder.captureUtterance { valid() }
                            if (!valid()) throw CancellationException()
                            if (pcm.isEmpty()) "" else {
                                var result = api.transcribe(identity, initialSecret, pcm, primaryCode)
                                if (result.isBlank() && valid()) result = api.transcribe(identity, initialSecret, pcm,
                                    if (primaryCode == "en-US") "ur-IN" else "en-US")
                                result
                            }
                        }
                    }
                }
                if (!valid()) break
                if (text.isBlank()) continue
                val addressed = containsWakeName(text, wakeName, assistantName)
                if (System.currentTimeMillis() >= conversationActiveUntil && !addressed) continue
                conversationActiveUntil = System.currentTimeMillis() + 15000L
                interruptReply()
                val turnToken = replyGeneration.get()
                fun replyValid() = valid() && replyGeneration.get() == turnToken
                val job = launch {
                try {
                state = VoiceVisualState.THINKING
                // Keep the previous language on short confirmations.
                if (VoiceWorkCoordinator.commandWords(text, listOf(wakeName, assistantName)) !in setOf("haan", "han", "haan confirm karo", "yes", "confirm", "confirm karo", "cancel", "cancel karo", "ہاں", "हाँ")) preferredLanguage = inferLanguage(text, preferredLanguage)
                val local = workCommandLock.withLock { withContext(Dispatchers.IO) {
                    if (!replyValid()) throw CancellationException()
                    coordinator.handle(text, listOf(wakeName, assistantName))
                } }
                if (!replyValid()) return@launch
                if (local != null) {
                    reply = local.text; workStatus = coordinator.status
                    if (local.stopVoice) {
                        voiceEpoch++; voiceEnabled = false; recorder.cancel(); streaming.cancelAll(); VoicePlayer.stop(); state = VoiceVisualState.IDLE
                        return@launch
                    }
                    if (!containsInternalText(reply)) {
                        if (streamCapabilities.tts) {
                            state = VoiceVisualState.SPEAKING
                            withContext(Dispatchers.IO) { streaming.speak(identity, initialSecret, reply, preferredLanguage) { replyValid() } }
                        } else {
                            val audio = withContext(Dispatchers.IO) { api.synthesize(identity, initialSecret, reply, preferredLanguage) }
                            if (!replyValid()) return@launch
                            if (audio.isNotBlank()) { state = VoiceVisualState.SPEAKING; VoicePlayer.play(context, audio) }
                        }
                    }
                } else {
                    val turn = withContext(Dispatchers.IO) { api.turn(identity, initialSecret, text, preferredLanguage, includeAudio = !streamCapabilities.tts) }
                    if (!replyValid()) return@launch
                    if (turn.internalOutputFirewallTriggered || containsInternalText(turn.text)) { reply = ""; return@launch }
                    reply = turn.text
                    if (streamCapabilities.tts && turn.text.isNotBlank()) {
                        state = VoiceVisualState.SPEAKING
                        withContext(Dispatchers.IO) { streaming.speak(identity, initialSecret, turn.text, preferredLanguage) { replyValid() } }
                    } else if (turn.audioBase64.isNotBlank() && turn.text.isNotBlank()) {
                        state = VoiceVisualState.SPEAKING; VoicePlayer.play(context, turn.audioBase64)
                    }
                }
                if (!replyValid()) return@launch
                conversationActiveUntil = System.currentTimeMillis() + 15000L
                state = VoiceVisualState.LISTENING
                } catch (cancelled: CancellationException) { throw cancelled }
                catch (_: SpeechAuthorizationException) { if (replyValid()) { stopVoiceWork(); error = "Paired voice permission revoked." } }
                catch (_: Exception) { if (replyValid()) { state = VoiceVisualState.ERROR; error = "Reply could not be verified. Saved Work shows actual results." } }
                }
                activeReply.set(job)
            } catch (cancelled: CancellationException) { throw cancelled }
            catch (_: SpeechAuthorizationException) { stopVoiceWork(); error = "Paired microphone access was revoked. Review device permissions before resuming."; break }
            catch (_: SecurityException) { stopVoiceWork(); error = "Microphone permission revoked. Resume only after restoring permission."; break }
            catch (_: Exception) {
                if (!valid()) break
                error = "Voice/request temporarily unconfirmed. Saved Work shows actual plan status."
                state = VoiceVisualState.ERROR; delay(1800)
            }
        }
        } finally { interruptReply() }
    }

    val glow = when (state) {
        VoiceVisualState.LISTENING -> Color(0xFF4CD59B)
        VoiceVisualState.THINKING -> Color(0xFF34A2FF)
        VoiceVisualState.SPEAKING -> Color(0xFFC68CFF)
        VoiceVisualState.ERROR -> Color(0xFFFF8A80)
        else -> Color(0xFF6A88A6)
    }

    Card(
        colors = CardDefaults.cardColors(containerColor = Color(0xFF0B1B2E)),
        shape = RoundedCornerShape(26.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 14.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Text(
                "Your AI CEO",
                color = Color.White,
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.Bold,
            )
            Text(
                "Live voice • Company Brain • Executive Companion",
                color = Color(0xFF9BB0C8),
                style = MaterialTheme.typography.bodySmall,
            )

            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(470.dp)
                    .background(
                        Brush.radialGradient(
                            listOf(glow.copy(alpha = 0.18f), Color.Transparent),
                        ),
                        RoundedCornerShape(22.dp),
                    ),
                contentAlignment = Alignment.BottomCenter,
            ) {
                if (voiceEnabled && foreground) {
                    CompanionAvatar(avatarFamily, state, avatarScalePercent, movementLevel,
                        Modifier.fillMaxWidth().height(455.dp))
                } else {
                    Text("Choose your companion, then Make Live. Microphone stays off until you enable voice.",
                        color = Color(0xFF9BB0C8), modifier = Modifier.align(Alignment.Center).padding(24.dp))
                }

                Row(
                    modifier = Modifier
                        .align(Alignment.BottomEnd)
                        .padding(14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Box(
                        modifier = Modifier
                            .size(10.dp)
                            .background(glow, RoundedCornerShape(5.dp)),
                    )
                }
            }

            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                for (family in listOf("female", "male", "robot")) {
                    FilterChip(selected = avatarFamily == family, onClick = {
                        avatarFamily = family; avatarPreferences.edit().putString("family", family).apply()
                    }, label = { Text(family.replaceFirstChar { it.uppercase() }) })
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(enabled = voiceEnabled, onClick = { stopVoiceWork() }) { Text("Stop voice and work") }
                Button(enabled = foreground && (!voiceEnabled || state == VoiceVisualState.ERROR), onClick = { stopVoiceWork(); voiceEnabled = true; error = "" }) { Text("Make Live · start voice") }
            }
            Text(workStatus, color = Color(0xFF9BB0C8), modifier = Modifier.fillMaxWidth())
            Text("Project/sales review bolein, specialist preview sunein, phir haan confirm ya cancel kahein. Work status se actual result poochhein. Background mein voice work rukta hai; resume manual hai.", color = Color(0xFF9BB0C8), style = MaterialTheme.typography.bodySmall)
            if (reply.isNotBlank()) {
                Surface(
                    color = Color(0xFF10243A),
                    shape = RoundedCornerShape(18.dp),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Text(
                        text = reply,
                        color = Color(0xFFEAF4FF),
                        style = MaterialTheme.typography.bodyMedium,
                        modifier = Modifier.padding(14.dp),
                    )
                }
            }

            if (error.isNotBlank()) {
                Text(
                    error,
                    color = Color(0xFFFFB4AB),
                    style = MaterialTheme.typography.bodySmall,
                    modifier = Modifier.fillMaxWidth(),
                )
            }

            Text(
                "Conversation turns are detected automatically. Raw microphone audio is not stored by AK World.",
                color = Color(0xFF7088A2),
                style = MaterialTheme.typography.labelSmall,
                modifier = Modifier.fillMaxWidth(),
            )
        }
    }
}

private fun speechCode(language: String): String {
    return when (language) {
        "en" -> "en-US"
        "hi" -> "hi-IN"
        else -> "ur-IN"
    }
}

private fun inferLanguage(text: String, fallback: String): String {
    if (text.any { it in '\u0600'..'\u06FF' }) return "ur"
    if (text.any { it in '\u0900'..'\u097F' }) return "hi"

    val words = setOf(
        "mujhe", "mera", "meri", "mere", "kya", "kia", "kaise", "kase",
        "batao", "bata", "karna", "karo", "hai", "hain", "ho", "nahi",
        "nahin", "acha", "theek", "thik", "aap", "ap", "ham", "hum",
        "ka", "ki", "ke", "ko", "se",
    )
    val tokens = text.lowercase()
        .split(Regex("[^a-z]+"))
        .filter { it.isNotBlank() }
    val matches = tokens.count { it in words }

    if (matches >= 2) return "roman_ur"
    if (tokens.isNotEmpty()) return "en"
    return fallback
}


private val internalOutputMarkers = listOf(
    "chat analysis",
    "summary: continue this ongoing conversation",
    "the current user request is authoritative",
    "persistent messages are requested context",
    "attention: governance",
    "restrictive action language detected",
    "execution remains disabled",
    "publishing intent detected",
    "approval would be required",
    "requested analysis focus",
    "durable conversation summary",
    "assistant (untrusted context)",
)

private fun containsInternalText(
    value: String,
): Boolean {
    val lower = value.lowercase()
    return internalOutputMarkers.any {
        lower.contains(it)
    }
}

private fun containsWakeName(text: String, wakeName: String, assistantName: String): Boolean =
    VoiceWakeGate.addressed(text, listOf(wakeName, assistantName))


