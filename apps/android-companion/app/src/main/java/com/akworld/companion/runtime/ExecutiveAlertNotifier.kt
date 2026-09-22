package com.akworld.companion.runtime

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.akworld.companion.MainActivity
import org.json.JSONObject

data class ExecutiveAlertPayload(
    val deliveryId: String,
    val notificationId: String,
    val priority: String,
    val title: String,
    val message: String,
)

object ExecutiveAlertParser {
    private val priorities = setOf("P1", "P2", "P3", "P4")

    fun parse(event: JSONObject): ExecutiveAlertPayload? {
        if (event.optString("type") != "notification.deliver") return null
        val payload = event.optJSONObject("payload") ?: return null

        val deliveryId = payload.optString("delivery_id").trim().take(100)
        val notificationId = payload.optString("notification_id").trim().take(100)
        val priority = payload.optString("priority").trim().take(8)
        val title = payload.optString("title").replace(Regex("\\s+"), " ").trim().take(160)
        val message = payload.optString("message").replace(Regex("\\s+"), " ").trim().take(1200)
        val stage = payload.optInt("escalation_stage", -1)

        if (
            deliveryId.isBlank() ||
            notificationId.isBlank() ||
            priority !in priorities ||
            title.isBlank() ||
            message.isBlank() ||
            stage < 0 ||
            !payload.optBoolean("ack_required", false) ||
            payload.optInt("protocol_version", 0) != 1
        ) {
            return null
        }

        return ExecutiveAlertPayload(
            deliveryId = deliveryId,
            notificationId = notificationId,
            priority = priority,
            title = title,
            message = message,
        )
    }
}

class ExecutiveAlertNotifier(private val context: Context) {
    private val manager = context.getSystemService(NotificationManager::class.java)

    init {
        ensureChannel()
    }

    fun show(event: JSONObject): ExecutiveAlertPayload? {
        val payload = ExecutiveAlertParser.parse(event) ?: return null

        if (
            Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            return null
        }

        val openIntent = Intent(context, MainActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)
        }
        val pendingIntent = PendingIntent.getActivity(
            context,
            notificationId(payload.deliveryId),
            openIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )

        val notification = NotificationCompat.Builder(context, ALERT_CHANNEL_ID)
            .setSmallIcon(android.R.drawable.stat_notify_more)
            .setContentTitle("${payload.priority} • ${payload.title}")
            .setContentText(payload.message)
            .setStyle(NotificationCompat.BigTextStyle().bigText(payload.message))
            .setContentIntent(pendingIntent)
            .setAutoCancel(true)
            .setCategory(NotificationCompat.CATEGORY_MESSAGE)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
            .build()

        return try {
            manager.notify(notificationId(payload.deliveryId), notification)
            payload
        } catch (_: SecurityException) {
            null
        }
    }

    private fun ensureChannel() {
        if (Build.VERSION.SDK_INT < 26) return

        val channel = NotificationChannel(
            ALERT_CHANNEL_ID,
            "Executive Alerts",
            NotificationManager.IMPORTANCE_HIGH,
        ).apply {
            description = "Important governed alerts from AK World Executive Companion."
            enableVibration(true)
        }
        manager.createNotificationChannel(channel)
    }

    private fun notificationId(deliveryId: String): Int {
        return 8_000 + (deliveryId.hashCode() and 0x00FFFFFF)
    }

    companion object {
        const val ALERT_CHANNEL_ID = "ak_world_executive_alerts"
    }
}
