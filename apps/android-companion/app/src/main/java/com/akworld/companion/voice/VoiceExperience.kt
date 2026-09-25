package com.akworld.companion.voice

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

@Composable
fun VoiceExperience(identity: StoredIdentity) {
    val context = LocalContext.current
    val recorder = remember { PcmRecorder() }
    val api = remember { VoiceApi() }

    var state by remember { mutableStateOf(VoiceVisualState.IDLE) }
    var reply by remember { mutableStateOf("") }
    var error by remember { mutableStateOf("") }
    var preferredLanguage by remember { mutableStateOf("roman_ur") }
    var assistantName by remember { mutableStateOf("Executive Companion") }
    var wakeName by remember { mutableStateOf("Astra") }
    var avatarScalePercent by remember { mutableStateOf(100) }
    var conversationActiveUntil by remember { mutableStateOf(0L) }
    var micGranted by remember {
        mutableStateOf(
            ContextCompat.checkSelfPermission(
                context,
                Manifest.permission.RECORD_AUDIO,
            ) == PackageManager.PERMISSION_GRANTED,
        )
    }

    val permission = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        micGranted = granted
        if (!granted) {
            state = VoiceVisualState.ERROR
            error = "Microphone permission is required for live conversation."
        }
    }

    LaunchedEffect(Unit) {
        if (!micGranted) permission.launch(Manifest.permission.RECORD_AUDIO)
    }

    DisposableEffect(Unit) {
        onDispose {
            recorder.cancel()
            VoicePlayer.stop()
        }
    }

    LaunchedEffect(identity.deviceId, micGranted) {
        if (!micGranted) return@LaunchedEffect

        val initialSecret = SecureIdentityStore(context).loadSecret()
            ?: throw IllegalStateException("Secure device credential is unavailable.")

        val initialProfile = withContext(Dispatchers.IO) {
            api.profile(identity, initialSecret)
        }

        assistantName = initialProfile.assistantName
        wakeName = initialProfile.wakeName
        preferredLanguage = initialProfile.preferredLanguage
        avatarScalePercent = initialProfile.avatarScale

        while (isActive) {
            try {
                error = ""
                state = VoiceVisualState.IDLE

                val pcm = withContext(Dispatchers.IO) { recorder.captureUtterance() }
                if (!isActive) break
                if (pcm.isEmpty()) {
                    delay(180)
                    continue
                }

                state = VoiceVisualState.THINKING
                val secret = SecureIdentityStore(context).loadSecret()
                    ?: throw IllegalStateException("Secure device credential is unavailable.")

                val primaryCode = speechCode(preferredLanguage)
                var text = withContext(Dispatchers.IO) {
                    api.transcribe(identity, secret, pcm, primaryCode)
                }

                if (text.isBlank()) {
                    val fallbackCode = if (primaryCode == "en-US") "ur-IN" else "en-US"
                    text = withContext(Dispatchers.IO) {
                        api.transcribe(identity, secret, pcm, fallbackCode)
                    }
                }

                if (text.isBlank()) {
                    state = VoiceVisualState.IDLE
                    continue
                }

                val now = System.currentTimeMillis()
                val addressed = containsWakeName(
                    text,
                    wakeName,
                    assistantName,
                )
                val activeConversation =
                    now < conversationActiveUntil

                if (!activeConversation && !addressed) {
                    state = VoiceVisualState.IDLE
                    continue
                }

                conversationActiveUntil =
                    now + 45_000L

                preferredLanguage =
                    inferLanguage(
                        text,
                        preferredLanguage,
                    )

                val turn = withContext(Dispatchers.IO) {
                    api.turn(
                        identity,
                        secret,
                        text,
                        preferredLanguage,
                    )
                }

                if (
                    turn.internalOutputFirewallTriggered ||
                    containsInternalText(turn.text)
                ) {
                    reply = ""
                    state = VoiceVisualState.IDLE
                    continue
                }

                reply = turn.text

                if (
                    turn.audioBase64.isNotBlank() &&
                    turn.text.isNotBlank()
                ) {
                    state = VoiceVisualState.SPEAKING
                    VoicePlayer.play(
                        context,
                        turn.audioBase64,
                    )
                }

                conversationActiveUntil =
                    System.currentTimeMillis() +
                    45_000L

                state = VoiceVisualState.LISTENING
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (failure: Throwable) {
                error = failure.message ?: "Voice conversation temporarily unavailable."
                state = VoiceVisualState.ERROR
                delay(1800)
            }
        }
    }

    val transition = rememberInfiniteTransition(label = "executive-avatar")
    val floatY by transition.animateFloat(
        initialValue = 0f,
        targetValue = -9f,
        animationSpec = infiniteRepeatable(
            animation = tween(2200),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "float-y",
    )
    val swayX by transition.animateFloat(
        initialValue = -4f,
        targetValue = 5f,
        animationSpec = infiniteRepeatable(
            animation = tween(4200),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "sway-x",
    )

    val scale = when (state) {
        VoiceVisualState.SPEAKING -> 1.018f
        VoiceVisualState.THINKING -> 1.008f
        else -> 1f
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
                Image(
                    painter = painterResource(R.drawable.executive_companion_avatar),
                    contentDescription = null,
                    contentScale = ContentScale.Fit,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(455.dp)
                        .graphicsLayer {
                            translationX = swayX
                            translationY = floatY
                            scaleX = scale * (avatarScalePercent / 100f)
                            scaleY = scale * (avatarScalePercent / 100f)
                        },
                )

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

private fun normalizeWakeText(
    value: String,
): String {
    return value
        .lowercase()
        .replace(
            Regex("[^\\p{L}\\p{N}\\s]"),
            " ",
        )
        .replace(
            Regex("\\s+"),
            " ",
        )
        .trim()
}

private fun containsWakeName(
    text: String,
    wakeName: String,
    assistantName: String,
): Boolean {
    val normalized =
        normalizeWakeText(text)

    return listOf(
        wakeName,
        assistantName,
    )
        .map(::normalizeWakeText)
        .filter { it.length >= 2 }
        .any { name ->
            normalized == name ||
                normalized.startsWith(
                    "$name ",
                ) ||
                normalized.contains(
                    " $name ",
                )
        }
}
