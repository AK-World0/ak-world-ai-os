package com.akworld.companion.voice

import android.util.Base64
import com.akworld.companion.security.StoredIdentity
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

class VoiceApi {
    private val client = OkHttpClient.Builder()
        .callTimeout(75, TimeUnit.SECONDS)
        .build()

    private val jsonType =
        "application/json; charset=utf-8".toMediaType()

    private fun execute(request: Request): JSONObject {
        client.newCall(request).execute().use { response ->
            val raw = response.body?.string().orEmpty()
            val data = runCatching {
                JSONObject(raw)
            }.getOrElse {
                JSONObject()
            }

            if (!response.isSuccessful) {
                throw IllegalStateException(
                    data.optString(
                        "detail",
                        "Voice request failed.",
                    ),
                )
            }

            return data
        }
    }

    private fun post(
        identity: StoredIdentity,
        secret: String,
        route: String,
        body: JSONObject,
    ): JSONObject {
        return execute(
            Request.Builder()
                .url(
                    identity.apiBaseUrl.trimEnd('/') +
                        "/device-voice/" +
                        route,
                )
                .addHeader(
                    "X-AK-Device-Secret",
                    secret,
                )
                .post(
                    body.toString()
                        .toRequestBody(jsonType),
                )
                .build(),
        )
    }

    private fun get(
        identity: StoredIdentity,
        secret: String,
        route: String,
    ): JSONObject {
        return execute(
            Request.Builder()
                .url(
                    identity.apiBaseUrl.trimEnd('/') +
                        "/device-voice/" +
                        route,
                )
                .addHeader(
                    "X-AK-Device-Secret",
                    secret,
                )
                .get()
                .build(),
        )
    }

    fun profile(
        identity: StoredIdentity,
        secret: String,
    ): VoiceProfile {
        val data =
            get(identity, secret, "profile")

        return VoiceProfile(
            avatarId = data.optString("avatar_id", "executive_female_1"),
            assistantName = data.optString(
                "assistant_name",
                "Executive Companion",
            ),
            wakeName = data.optString(
                "wake_name",
                "Astra",
            ),
            preferredLanguage = data.optString(
                "preferred_language",
                "roman_ur",
            ),
            avatarScale = data.optInt(
                "avatar_scale",
                100,
            ).coerceIn(55, 180),
            personalityStyle = data.optString(
                "personality_style",
                "adaptive",
            ),
            movementLevel = data.optString(
                "movement_level",
                "normal",
            ),
            proactiveSpeech = data.optBoolean(
                "proactive_speech",
                false,
            ),
        )
    }

    fun capabilities(identity: StoredIdentity, secret: String): VoiceStreamCapabilities {
        val data = get(identity, secret, "capabilities")
        return VoiceStreamCapabilities(
            data.optBoolean("streaming_enabled", data.optBoolean("streaming_asr", false)),
            data.optBoolean("streaming_asr", false), data.optBoolean("streaming_tts", false),
        )
    }

    fun synthesize(identity: StoredIdentity, secret: String, text: String, language: String): String =
        post(identity, secret, "synthesize", JSONObject().put("text", text.take(3900)).put("preferred_language", language)).optString("audio_base64")

    fun transcribe(
        identity: StoredIdentity,
        secret: String,
        pcm: ByteArray,
        languageCode: String,
    ): String {
        val data = post(
            identity,
            secret,
            "transcribe",
            JSONObject()
                .put(
                    "audio_base64",
                    Base64.encodeToString(
                        pcm,
                        Base64.NO_WRAP,
                    ),
                )
                .put(
                    "encoding",
                    "LINEAR16",
                )
                .put(
                    "sample_rate_hertz",
                    16000,
                )
                .put(
                    "language_code",
                    languageCode,
                ),
        )

        return data
            .optString("transcript", "")
            .trim()
    }

    fun turn(
        identity: StoredIdentity,
        secret: String,
        text: String,
        preferredLanguage: String,
        includeAudio: Boolean = true,
    ): VoiceTurnResult {
        val data = post(
            identity,
            secret,
            "turn",
            JSONObject()
                .put("content", text)
                .put("include_audio", includeAudio)
                .put(
                    "preferred_language",
                    preferredLanguage,
                )
                .put(
                    "use_company_brain",
                    true,
                ),
        )

        return VoiceTurnResult(
            text = data
                .optString(
                    "response_text",
                    "",
                )
                .trim(),
            audioBase64 = data.optString(
                "audio_base64",
                "",
            ),
            internalOutputFirewallTriggered =
                data.optBoolean(
                    "internal_output_firewall_triggered",
                    false,
                ),
        )
    }
}

data class VoiceProfile(
    val assistantName: String,
    val wakeName: String,
    val preferredLanguage: String,
    val avatarScale: Int,
    val personalityStyle: String,
    val movementLevel: String,
    val proactiveSpeech: Boolean,
    val avatarId: String = "executive_female_1",
)

data class VoiceTurnResult(
    val text: String,
    val audioBase64: String,
    val internalOutputFirewallTriggered: Boolean,
)


data class VoiceStreamCapabilities(val enabled: Boolean, val asr: Boolean, val tts: Boolean)

