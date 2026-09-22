package com.akworld.companion.network

import android.content.Context
import com.akworld.companion.runtime.ActionExecutor
import com.akworld.companion.runtime.CompanionConfig
import com.akworld.companion.runtime.CompanionConnectionStatus
import com.akworld.companion.runtime.CompanionState
import com.akworld.companion.runtime.ExecutiveAlertNotifier
import com.akworld.companion.security.StoredIdentity
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.TimeUnit
import kotlin.math.min

class RealtimeClient(
    context: Context,
    private val identity: StoredIdentity,
    private val deviceSecret: String,
) {
    private val appContext = context.applicationContext
    private val client = OkHttpClient.Builder()
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .pingInterval(30, TimeUnit.SECONDS)
        .build()
    private val scheduler = Executors.newScheduledThreadPool(2)
    private val execution = Executors.newSingleThreadExecutor()
    private val actionExecutor = ActionExecutor(appContext)
    private val pendingCommands = ConcurrentHashMap<String, JSONObject>()

    @Volatile
    private var stopped = true

    @Volatile
    private var socket: WebSocket? = null

    @Volatile
    private var reconnectMs = RECONNECT_MIN_MS

    private val alertNotifier = ExecutiveAlertNotifier(context)
    private val displayedNotificationIds = LinkedHashSet<String>()
    private var heartbeatFuture: ScheduledFuture<*>? = null

    fun start() {
        if (!stopped) return
        stopped = false
        connect()
    }

    fun stop() {
        stopped = true
        heartbeatFuture?.cancel(true)
        heartbeatFuture = null
        socket?.send(JSONObject().put("type", "disconnect").toString())
        socket?.close(1000, "Android Companion stopped")
        socket = null
        pendingCommands.clear()
        scheduler.shutdownNow()
        execution.shutdownNow()
        client.dispatcher.executorService.shutdown()
        CompanionState.update(CompanionConnectionStatus.OFFLINE)
    }

    private fun connect() {
        if (stopped) return
        CompanionState.update(CompanionConnectionStatus.CONNECTING)

        val request = Request.Builder()
            .url(CompanionConfig.realtimeUrl(identity.apiBaseUrl))
            .header("X-AK-Device-Secret", deviceSecret)
            .build()

        socket = client.newWebSocket(request, Listener())
    }

    private fun scheduleReconnect() {
        if (stopped || scheduler.isShutdown) return
        val delay = reconnectMs
        reconnectMs = min(RECONNECT_MAX_MS, reconnectMs * 2)
        scheduler.schedule({ connect() }, delay, TimeUnit.MILLISECONDS)
    }

    private fun startHeartbeat(seconds: Long) {
        heartbeatFuture?.cancel(false)
        val interval = seconds.coerceAtLeast(5)
        heartbeatFuture = scheduler.scheduleAtFixedRate(
            { sendHeartbeat() },
            interval,
            interval,
            TimeUnit.SECONDS,
        )
    }

    private fun sendHeartbeat() {
        send(
            JSONObject()
                .put("type", "heartbeat")
                .put("presence_state", "idle"),
        )
    }

    private fun send(payload: JSONObject): Boolean {
        return socket?.send(payload.toString()) == true
    }

    private fun handleMessage(text: String) {
        val message = runCatching { JSONObject(text) }.getOrNull() ?: return
        when (message.optString("type")) {
            "presence.ready" -> {
                reconnectMs = RECONNECT_MIN_MS
                CompanionState.update(CompanionConnectionStatus.ONLINE)
                val heartbeatSeconds = message.optLong("heartbeat_interval_seconds", 20)
                sendHeartbeat()
                startHeartbeat(heartbeatSeconds)
            }

            "notification.deliver" -> handleNotification(message)
            "device.command" -> handleCommand(message)
            "command.state" -> handleCommandState(message)

            "error" -> {
                CompanionState.update(
                    CompanionConnectionStatus.ERROR,
                    message.optString("message", "Realtime protocol error."),
                )
            }
        }
    }

    private fun handleNotification(message: JSONObject) {
        val payload = message.optJSONObject("payload") ?: return
        val deliveryId = payload.optString("delivery_id").trim()
        val notificationId = payload.optString("notification_id").trim()

        if (deliveryId.isBlank() || notificationId.isBlank()) return

        fun acknowledgeDisplayed() {
            send(
                JSONObject()
                    .put("type", "notification.ack")
                    .put("delivery_id", deliveryId)
                    .put("notification_id", notificationId)
                    .put("displayed", true)
                    .put("note", "Android Executive Companion posted the visible local alert.")
                    .put("protocol_version", 1),
            )
        }

        if (displayedNotificationIds.contains(deliveryId)) {
            acknowledgeDisplayed()
            return
        }

        val shown = alertNotifier.show(message) ?: return
        if (shown.deliveryId != deliveryId || shown.notificationId != notificationId) return

        displayedNotificationIds.add(deliveryId)
        while (displayedNotificationIds.size > MAX_DISPLAYED_NOTIFICATION_IDS) {
            val iterator = displayedNotificationIds.iterator()
            if (iterator.hasNext()) {
                iterator.next()
                iterator.remove()
            } else {
                break
            }
        }

        acknowledgeDisplayed()
    }

    private fun handleCommand(message: JSONObject) {
        val command = message.optJSONObject("payload") ?: return
        val commandId = command.optString("command_id")
        if (commandId.isBlank()) return

        val protocolVersion = command.optInt("protocol_version", 0)
        val ackRequired = command.optBoolean("ack_required", false)
        if (!ackRequired || protocolVersion != 1) {
            send(
                JSONObject()
                    .put("type", "command.ack")
                    .put("command_id", commandId)
                    .put("accepted", false)
                    .put("note", "Unsupported command protocol."),
            )
            return
        }

        pendingCommands[commandId] = command
        send(
            JSONObject()
                .put("type", "command.ack")
                .put("command_id", commandId)
                .put("accepted", true)
                .put("note", "Android Companion V1 accepted command for local policy evaluation."),
        )
    }

    private fun handleCommandState(message: JSONObject) {
        val commandId = message.optString("command_id")
        if (commandId.isBlank()) return
        if (message.optString("status") != "acknowledged" || !message.optBoolean("execute", false)) {
            return
        }

        val command = pendingCommands.remove(commandId) ?: return
        execution.execute {
            val result = actionExecutor.execute(command)
            val payload = JSONObject()
                .put("type", "command.result")
                .put("command_id", commandId)
                .put("outcome", result.outcome)
                .put("result", result.result)
                .put("verification", result.verification)

            if (result.errorMessage != null) {
                payload.put("error_message", result.errorMessage)
            } else {
                payload.put("error_message", JSONObject.NULL)
            }
            send(payload)
        }
    }

    private inner class Listener : WebSocketListener() {
        override fun onOpen(webSocket: WebSocket, response: Response) {
            socket = webSocket
        }

        override fun onMessage(webSocket: WebSocket, text: String) {
            handleMessage(text)
        }

        override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
            heartbeatFuture?.cancel(false)
            heartbeatFuture = null
            socket = null

            if (stopped) return
            if (code == 4401) {
                stopped = true
                CompanionState.update(
                    CompanionConnectionStatus.ERROR,
                    "Device credential was rejected or revoked.",
                )
                return
            }
            CompanionState.update(
                CompanionConnectionStatus.OFFLINE,
                reason.ifBlank { "Realtime connection closed ($code)." },
            )
            scheduleReconnect()
        }

        override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
            heartbeatFuture?.cancel(false)
            heartbeatFuture = null
            socket = null
            if (stopped) return

            val code = response?.code
            if (code == 401 || code == 403) {
                stopped = true
                CompanionState.update(
                    CompanionConnectionStatus.ERROR,
                    "Device credential was rejected.",
                )
                return
            }

            CompanionState.update(
                CompanionConnectionStatus.OFFLINE,
                t.message ?: "Realtime connection failed.",
            )
            scheduleReconnect()
        }
    }

    companion object {
        private const val RECONNECT_MIN_MS = 1_000L
        private const val RECONNECT_MAX_MS = 30_000L
        private const val MAX_DISPLAYED_NOTIFICATION_IDS = 500
    }
}
