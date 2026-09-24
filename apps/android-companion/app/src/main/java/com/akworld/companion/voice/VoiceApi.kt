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
    private val client = OkHttpClient.Builder().callTimeout(75, TimeUnit.SECONDS).build()
    private val jsonType = "application/json; charset=utf-8".toMediaType()

    private fun call(identity: StoredIdentity, secret: String, route: String, body: JSONObject): JSONObject {
        val req = Request.Builder()
            .url(identity.apiBaseUrl.trimEnd('/') + "/device-voice/" + route)
            .addHeader("X-AK-Device-Secret", secret)
            .post(body.toString().toRequestBody(jsonType))
            .build()
        client.newCall(req).execute().use { response ->
            val raw = response.body?.string().orEmpty()
            val data = runCatching { JSONObject(raw) }.getOrElse { JSONObject() }
            if (!response.isSuccessful) throw IllegalStateException(data.optString("detail", "Voice request failed."))
            return data
        }
    }

    fun transcribe(identity: StoredIdentity, secret: String, pcm: ByteArray, languageCode: String): String {
        val data = call(identity, secret, "transcribe", JSONObject()
            .put("audio_base64", Base64.encodeToString(pcm, Base64.NO_WRAP))
            .put("encoding", "LINEAR16")
            .put("sample_rate_hertz", 16000)
            .put("language_code", languageCode))
        return data.optString("transcript", "").trim()
    }

    fun turn(identity: StoredIdentity, secret: String, text: String, preferredLanguage: String): VoiceTurnResult {
        val data = call(identity, secret, "turn", JSONObject()
            .put("content", text)
            .put("preferred_language", preferredLanguage)
            .put("use_company_brain", true))
        return VoiceTurnResult(data.optString("response_text", ""), data.optString("audio_base64", ""))
    }
}

data class VoiceTurnResult(val text: String, val audioBase64: String)
