package com.akworld.companion.network

import com.akworld.companion.security.StoredIdentity
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import com.akworld.companion.voice.*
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
                throw VoiceWorkHttpError(result.code, if (result.code == 404) "Work features are unavailable on this backend version." else "Work request ${result.code}: $detail")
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
    fun voiceTransport(identity: StoredIdentity, secret: String): VoiceWorkTransport = object : VoiceWorkTransport {
        private fun payload(value: VoicePlanRequest) = JSONObject().put("objective", value.objective)
            .put("reviews", JSONArray(value.reviews)).put("idempotency_key", value.key)
        private fun receipt(value: JSONObject): VoicePlanReceipt {
            val parts = mutableListOf<String>()
            val steps = value.optJSONArray("steps")
            val counters = setOf("projects", "tasks", "pending_approvals", "active_jobs", "leads", "accounts", "opportunities", "followups", "conversations", "brain_sources")
            if (steps != null) for (i in 0 until minOf(steps.length(), 5)) {
                val step = steps.optJSONObject(i) ?: continue
                if (step.optString("status") != "completed") continue
                val evidence = step.optJSONObject("evidence")
                val counts = counters.mapNotNull { name ->
                    val n = evidence?.opt(name)
                    if ((n is Int || n is Long) && (n as Number).toLong() >= 0) "${(n as Number).toLong()} $name" else null
                }.take(3)
                val mode = if (step.optString("execution_mode") == "provider_analysis" && step.optBoolean("provider_execution") && step.optBoolean("quality_passed")) "Provider analysis" else "Database evidence"
                parts.add(mode + if (counts.isNotEmpty()) ": " + counts.joinToString(", ") else " verified")
            }
            return VoicePlanReceipt(value.getString("id"), value.getString("status"), value.optString("source") == "verified_tenant_database", parts.joinToString("; ").take(1000))
        }
        private fun control(action: String, session: String, active: Boolean) {
            val data = request(identity, secret, "workforce/session/$action", JSONObject().put("session_id", id(session)))
            check(data.optString("session_id") == session && data.optBoolean("active") == active) { "Work session response unconfirmed" }
        }
        override fun preview(request: VoicePlanRequest): VoicePlanPreview {
            val data = this@CompanionWorkApi.request(identity, secret, "workforce/plans/preview", payload(request))
            val steps = data.getJSONArray("steps")
            val names = (0 until steps.length()).map { steps.getJSONObject(it).getString("agent_name").take(120) }
            return VoicePlanPreview(names, data.optString("source") == "verified_tenant_database" && data.optBoolean("requires_owner_confirmation") && names.size in 1..5 && names.all { it.isNotBlank() })
        }
        override fun start(session: String) = control("start", session, true)
        override fun renew(session: String) = control("renew", session, true)
        override fun stop(session: String) = control("stop", session, false)
        override fun submit(request: VoicePlanRequest, session: String) = receipt(this@CompanionWorkApi.request(identity, secret, "workforce/plans", payload(request).put("session_id", id(session))))
        override fun read(id: String) = receipt(this@CompanionWorkApi.request(identity, secret, "workforce/plans/${this@CompanionWorkApi.id(id)}"))
    }

}
