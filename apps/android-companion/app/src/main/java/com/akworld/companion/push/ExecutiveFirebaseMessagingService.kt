package com.akworld.companion.push

import com.akworld.companion.runtime.ExecutiveAlertNotifier
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import org.json.JSONObject

class ExecutiveFirebaseMessagingService : FirebaseMessagingService() {
    override fun onNewToken(token: String) {
        PushApi.registerToken(this, token)
    }

    override fun onMessageReceived(message: RemoteMessage) {
        val data = message.data
        if (data["type"] != "notification.deliver") return

        val deliveryId = data["delivery_id"].orEmpty().trim()
        val notificationId = data["notification_id"].orEmpty().trim()
        if (deliveryId.isBlank() || notificationId.isBlank()) return

        val event = JSONObject()
            .put("type", "notification.deliver")
            .put(
                "payload",
                JSONObject()
                    .put("delivery_id", deliveryId)
                    .put("notification_id", notificationId)
                    .put("category", data["category"].orEmpty())
                    .put("priority", data["priority"].orEmpty())
                    .put("title", data["title"].orEmpty())
                    .put("message", data["message"].orEmpty())
                    .put("escalation_stage", data["escalation_stage"]?.toIntOrNull() ?: -1)
                    .put("created_at", data["created_at"].orEmpty())
                    .put("ack_required", data["ack_required"] == "true")
                    .put("protocol_version", data["protocol_version"]?.toIntOrNull() ?: 0),
            )

        val dedupe = getSharedPreferences(DEDUPE_PREFS, MODE_PRIVATE)
        if (dedupe.getBoolean(deliveryId, false)) {
            PushApi.acknowledgeDisplayed(this, deliveryId, notificationId)
            return
        }

        val shown = ExecutiveAlertNotifier(this).show(event) ?: return
        if (shown.deliveryId != deliveryId || shown.notificationId != notificationId) return

        dedupe.edit().putBoolean(deliveryId, true).apply()
        PushApi.acknowledgeDisplayed(this, deliveryId, notificationId)
    }

    companion object {
        private const val DEDUPE_PREFS = "ak_world_fcm_delivery_dedupe"
    }
}
