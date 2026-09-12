package com.akworld.companion.network

import android.os.Build
import com.akworld.companion.runtime.CompanionConfig
import com.akworld.companion.security.SecureIdentityStore
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

data class PairingClaimResult(
    val deviceId: String,
    val tenantId: String,
    val status: String,
    val deviceSecret: String,
    val secretPrefix: String,
)

class PairingApi(
    private val store: SecureIdentityStore,
    private val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .build(),
) {
    fun claim(pairingToken: String): PairingClaimResult {
        val identity = store.readIdentity()
        val token = pairingToken.trim()
        require(token.isNotEmpty()) { "Pairing token is required." }

        val metadata = JSONObject()
            .put("manufacturer", Build.MANUFACTURER)
            .put("model", Build.MODEL)
            .put("sdk_int", Build.VERSION.SDK_INT)
            .put("abis", Build.SUPPORTED_ABIS.joinToString(","))
            .put("runtime", "android-native")

        val body = JSONObject()
            .put("pairing_token", token)
            .put("device_key", identity.deviceKey)
            .put("client_version", CompanionConfig.APP_VERSION)
            .put("os_version", "${Build.VERSION.RELEASE} (SDK ${Build.VERSION.SDK_INT})")
            .put("metadata", metadata)

        val request = Request.Builder()
            .url(identity.apiBaseUrl.trimEnd('/') + "/device-pairing/claim")
            .header("Accept", "application/json")
            .post(body.toString().toRequestBody(JSON_MEDIA_TYPE))
            .build()

        client.newCall(request).execute().use { response ->
            val text = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                throw IllegalStateException("Pairing failed (${response.code}): ${text.take(800)}")
            }
            val json = JSONObject(text)
            return PairingClaimResult(
                deviceId = json.getString("device_id"),
                tenantId = json.getString("tenant_id"),
                status = json.getString("status"),
                deviceSecret = json.getString("device_secret"),
                secretPrefix = json.getString("secret_prefix"),
            )
        }
    }

    companion object {
        private val JSON_MEDIA_TYPE = "application/json; charset=utf-8".toMediaType()
    }
}
