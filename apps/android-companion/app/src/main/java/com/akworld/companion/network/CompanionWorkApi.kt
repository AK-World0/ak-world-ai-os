package com.akworld.companion.network

import com.akworld.companion.security.StoredIdentity
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.UUID
import java.util.concurrent.TimeUnit

/** Fixed owner-bound work endpoints. Reuses secure pairing; never stores a new credential. */
class CompanionWorkApi {
    private val client = OkHttpClient.Builder().callTimeout(15, TimeUnit.SECONDS).build()
    private fun request(identity: StoredIdentity, secret: String, route: String, body: JSONObject? = null, method: String = "POST"): JSONObject {
        val builder = Request.Builder()
            .url(identity.apiBaseUrl.trimEnd('/') + "/device-voice/" + route)
            .header("X-AK-Device-Secret", secret)
        if (body == null) builder.get()
        else builder.method(method, body.toString().toRequestBody("application/json".toMediaType()))
        client.newCall(builder.build()).execute().use { result ->
            val raw = result.body?.string().orEmpty()
            val data = runCatching { JSONObject(raw.ifBlank { "{}" }) }.getOrDefault(JSONObject())
            if (!result.isSuccessful) {
                val detail = data.optString("detail").take(220)
                throw IllegalStateException(if (result.code == 404) "Work features are unavailable on this backend version." else "Work request ${result.code}: $detail")
            }
            return data
        }
    }
    private fun id(value: String): String {
        require(UUID.fromString(value).toString() == value.lowercase()) { "Invalid work record" }
        return value
    }
    fun reminders(identity: StoredIdentity, secret: String): List<JSONObject> {
        val items = request(identity, secret, "reminders").getJSONArray("reminders")
        return (0 until items.length()).map { items.getJSONObject(it) }
    }
    fun plans(identity: StoredIdentity, secret: String): List<JSONObject> {
        val items = request(identity, secret, "workforce/plans").getJSONArray("plans")
        return (0 until items.length()).map { items.getJSONObject(it) }
    }
    fun createReminder(identity: StoredIdentity, secret: String, title: String, due: String, zone: String, key: String): JSONObject =
        request(identity, secret, "reminders", JSONObject().put("title", title).put("due_at", due)
            .put("timezone", zone).put("idempotency_key", key))
    fun editReminder(identity: StoredIdentity, secret: String, reminderId: String, title: String, due: String, zone: String): JSONObject =
        request(identity, secret, "reminders/${id(reminderId)}", JSONObject().put("title", title)
            .put("due_at", due).put("timezone", zone), "PATCH")
    fun reminderAction(identity: StoredIdentity, secret: String, reminderId: String, action: String): JSONObject {
        require(action in setOf("cancel", "acknowledge", "complete"))
        return request(identity, secret, "reminders/${id(reminderId)}/$action", JSONObject())
    }
    fun cancelPlan(identity: StoredIdentity, secret: String, planId: String): JSONObject =
        request(identity, secret, "workforce/plans/${id(planId)}/cancel", JSONObject())
}
