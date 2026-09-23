package com.akworld.companion.runtime

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import com.akworld.companion.network.RealtimeClient
import com.akworld.companion.push.PushApi
import com.akworld.companion.security.SecureIdentityStore

class CompanionService : Service() {
    private var realtime: RealtimeClient? = null

    override fun onCreate() {
        super.onCreate()
        ensureNotificationChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopRuntime()
            stopSelf()
            return START_NOT_STICKY
        }

        startForegroundSafely()

        val store = SecureIdentityStore(this)
        val identity = store.readIdentity()
        val secret = store.loadSecret()

        if (!identity.paired || secret.isNullOrBlank()) {
            CompanionState.update(
                CompanionConnectionStatus.ERROR,
                "Secure device pairing is required.",
            )
            stopSelf()
            return START_NOT_STICKY
        }

        PushApi.registerCurrentToken(this)
        if (realtime == null) {
            realtime = RealtimeClient(this, identity, secret).also { it.start() }
        }
        return START_STICKY
    }

    override fun onDestroy() {
        stopRuntime()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun stopRuntime() {
        realtime?.stop()
        realtime = null
        CompanionState.update(CompanionConnectionStatus.OFFLINE)
    }

    private fun startForegroundSafely() {
        val notification = buildNotification()
        val type = if (Build.VERSION.SDK_INT >= 34) {
            ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
        } else {
            0
        }
        ServiceCompat.startForeground(
            this,
            NOTIFICATION_ID,
            notification,
            type,
        )
    }

    private fun ensureNotificationChannel() {
        if (Build.VERSION.SDK_INT < 26) return
        val channel = NotificationChannel(
            CHANNEL_ID,
            "Executive Companion connection",
            NotificationManager.IMPORTANCE_LOW,
        ).apply {
            description = "Keeps the owner-authorized Executive Companion realtime connection visible."
        }
        getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
    }

    private fun buildNotification(): Notification {
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.stat_notify_sync)
            .setContentTitle("AK World Executive Companion")
            .setContentText("Secure realtime companion connection is active.")
            .setOngoing(true)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .build()
    }

    companion object {
        private const val CHANNEL_ID = "ak_world_companion_connection"
        private const val NOTIFICATION_ID = 7001
        private const val ACTION_START = "com.akworld.companion.START"
        private const val ACTION_STOP = "com.akworld.companion.STOP"

        fun start(context: Context) {
            val intent = Intent(context, CompanionService::class.java).setAction(ACTION_START)
            ContextCompat.startForegroundService(context, intent)
        }

        fun stop(context: Context) {
            context.stopService(Intent(context, CompanionService::class.java))
        }
    }
}
