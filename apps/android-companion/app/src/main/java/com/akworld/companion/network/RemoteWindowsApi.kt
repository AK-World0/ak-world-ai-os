package com.akworld.companion.network

import com.akworld.companion.security.StoredIdentity
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

data class RemoteWindowsDevice(val id: String, val name: String, val online: Boolean)
data class RemoteWindowsReceipt(val id: String, val status: String, val verified: Boolean, val error: String)

data class RemoteWindowsHistory(val id: String, val action: String, val status: String, val verified: Boolean, val canCancel: Boolean)

class RemoteWindowsApi {
    private val client = OkHttpClient.Builder().callTimeout(20, TimeUnit.SECONDS).build()
    private fun request(identity: StoredIdentity, secret: String, route: String, data: JSONObject? = null): JSONObject {
        val builder = Request.Builder()
            .url(identity.apiBaseUrl.trimEnd('/') + "/device-voice/remote/windows" + route)
            .header("X-AK-Device-Secret", secret)
        if (data == null) builder.get()
        else builder.post(data.toString().toRequestBody("application/json".toMediaType()))
        client.newCall(builder.build()).execute().use { result ->
            val response = JSONObject(result.body?.string().orEmpty().ifBlank { "{}" })
            if (!result.isSuccessful) {
                throw IllegalStateException(response.optString("detail", "Remote request failed: ${result.code}"))
            }
            return response
        }
    }
    fun targets(identity: StoredIdentity, secret: String): List<RemoteWindowsDevice> {
        val array = request(identity, secret, "").optJSONArray("devices") ?: return emptyList()
        return (0 until array.length()).mapNotNull { index ->
            val item = array.optJSONObject(index) ?: return@mapNotNull null
            RemoteWindowsDevice(
                id = item.optString("id"),
                name = item.optString("name", "Windows PC"),
                online = item.optString("connection_state") == "online",
            )
        }
    }
    fun launch(identity: StoredIdentity, secret: String, target: String, app: String, key: String): RemoteWindowsReceipt {
        val data = request(identity, secret, "/launch", JSONObject()
            .put("target_device_id", target).put("app", app).put("idempotency_key", key))
        return RemoteWindowsReceipt(data.getString("command_id"), data.getString("status"), false, "")
    }
    fun createNote(
        identity: StoredIdentity, secret: String, target: String, filename: String, text: String, key: String,
    ): RemoteWindowsReceipt {
        val data = request(identity, secret, "/note", JSONObject()
            .put("target_device_id", target).put("filename", filename)
            .put("text", text).put("idempotency_key", key))
        return RemoteWindowsReceipt(data.getString("command_id"), data.getString("status"), false, "")
    }
    fun history(identity: StoredIdentity, secret: String): List<RemoteWindowsHistory> {
        val entries = request(identity, secret, "/history").optJSONArray("commands") ?: return emptyList()
        return (0 until entries.length()).mapNotNull { index ->
            val item = entries.optJSONObject(index) ?: return@mapNotNull null
            RemoteWindowsHistory(
                id = item.optString("command_id"), action = item.optString("action"),
                status = item.optString("status"), verified = item.optBoolean("verified"),
                canCancel = item.optBoolean("can_cancel"),
            )
        }
    }
    fun cancel(identity: StoredIdentity, secret: String, id: String): RemoteWindowsReceipt {
        val result = request(identity, secret, "/commands/$id/cancel", JSONObject())
        return RemoteWindowsReceipt(result.getString("command_id"), result.getString("status"), false, "")
    }
    fun status(identity: StoredIdentity, secret: String, id: String): RemoteWindowsReceipt {
        val data = request(identity, secret, "/commands/$id")
        return RemoteWindowsReceipt(
            id = data.getString("command_id"), status = data.getString("status"),
            verified = data.optBoolean("verified", false), error = data.optString("error"),
        )
    }
}
