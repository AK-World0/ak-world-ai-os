package com.akworld.companion.voice

import com.akworld.companion.security.StoredIdentity
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import okio.ByteString.Companion.toByteString
import org.json.JSONObject
import java.io.IOException
import java.util.ArrayDeque
import java.util.Base64
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.CompletableFuture
import java.util.concurrent.TimeUnit

internal class SpeechAuthorizationException : IOException("Paired microphone authorization unavailable.")
internal fun interface VoiceSocketFactory {
    fun open(request: Request, listener: WebSocketListener): WebSocket
}
internal fun voiceStreamRequest(base: String, secret: String, route: String, language: String? = null): Request {
    require(route in setOf("stream", "synthesize/stream"))
    val url = base.trimEnd('/').toHttpUrl()
    require(url.isHttps && url.username.isEmpty() && url.password.isEmpty() &&
        url.query == null && url.fragment == null) { "Secure companion endpoint required." }
    val builder = (url.toString().trimEnd('/') + "/device-voice/" + route).toHttpUrl().newBuilder()
    if (language != null) {
        require(language in setOf("en-US", "ur-IN", "hi-IN", "zh-CN"))
        builder.addQueryParameter("language", language)
    }
    return Request.Builder().url(builder.build()).header("X-AK-Device-Secret", secret).build()
}

internal class VoiceStreamingApi(
    factory: VoiceSocketFactory? = null,
    private val sinkFactory: () -> PcmStreamSink = { AndroidPcmStreamSink() },
) {
    private val client = OkHttpClient.Builder().followRedirects(false).followSslRedirects(false)
        .connectTimeout(8, TimeUnit.SECONDS).readTimeout(0, TimeUnit.SECONDS)
        .writeTimeout(8, TimeUnit.SECONDS).pingInterval(15, TimeUnit.SECONDS).build()
    private val sockets = factory ?: VoiceSocketFactory { request, listener -> client.newWebSocket(request, listener) }
    private val lock = Any()
    private val sessions = mutableSetOf<VoiceWire>()
    private var epoch = 0L
    private var playbackEpoch = 0L
    fun cancelAll() {
        val current = synchronized(lock) { epoch++; playbackEpoch++; sessions.toList().also { sessions.clear() } }
        current.forEach { it.cancel() }
    }
    fun cancelPlayback() {
        val current = synchronized(lock) {
            playbackEpoch++
            sessions.filter { !it.isRecognition }.also { sessions.removeAll(it.toSet()) }
        }
        current.forEach { it.cancel() }
    }
    private fun open(identity: StoredIdentity, secret: String, route: String, language: String? = null, token: Long, playbackToken: Long? = null): VoiceWire =
        synchronized(lock) {
            check(token == epoch && (playbackToken == null || playbackToken == playbackEpoch)) { "Voice session cancelled." }
            VoiceWire(voiceStreamRequest(identity.apiBaseUrl, secret, route, language),
                sockets, route == "stream").also { sessions.add(it) }
        }
    fun recognize(recorder: PcmRecorder, identity: StoredIdentity, secret: String, language: String,
                  valid: () -> Boolean, onSpeechStart: () -> Unit = {}): String {
        val token = synchronized(lock) { epoch }
        var wire: VoiceWire? = null
        try {
            val detected = recorder.captureStreaming(
                onStart = {
                    if (!valid()) throw IOException("Voice session cancelled.")
                    onSpeechStart()
                    wire = open(identity, secret, "stream", language, token)
                },
                valid = valid,
                playbackActive = { VoicePlaybackClock.isPlaying() },
                onFrame = { frame ->
                    if (!valid()) throw IOException("Voice session cancelled.")
                    wire!!.pcm(frame)
                },
            )
            if (!detected || !valid()) return ""
            wire!!.finishRecognition()
            return wire!!.transcript()
        } finally {
            wire?.let { it.cancel(); synchronized(lock) { sessions.remove(it) } }
        }
    }
    fun speak(identity: StoredIdentity, secret: String, text: String, language: String, valid: () -> Boolean) {
        for (part in speechTextChunks(text)) {
            if (part.isBlank()) continue
            if (!valid()) return
            speakPart(identity, secret, part, language, valid)
        }
    }
    private fun speakPart(identity: StoredIdentity, secret: String, text: String, language: String, valid: () -> Boolean) {
        require(text.isNotBlank() && text.length <= 3900)
        val token = synchronized(lock) { epoch }
        if (!valid()) return
        val playbackToken = synchronized(lock) { playbackEpoch }
        if (!valid()) return
        val wire = open(identity, secret, "synthesize/stream", token = token, playbackToken = playbackToken)
        val sink = sinkFactory()
        wire.onCancel = { sink.cancel() }
        try {
            wire.sendText(JSONObject().put("text", text).put("preferred_language", language).toString())
            var bytes = 0
            while (valid()) {
                val event = wire.event()
                when (event.getString("type")) {
                    "ready" -> wire.credit()
                    "audio" -> {
                        require(event.getString("mime_type") == "audio/wav")
                        val pcm = StreamWav.pcm(Base64.getDecoder().decode(event.getString("audio_base64")))
                        bytes += pcm.size
                        require(bytes <= 24000 * 2 * 120) { "Streaming playback budget exceeded." }
                        wire.credit() // At most one packet ahead of current playback.
                        sink.writeAligned(pcm, event.optJSONObject("alignment"))
                    }
                    "done" -> { sink.finish(); return }
                    else -> throw IOException("Unexpected speech response.")
                }
            }
        } finally {
            sink.cancel()
            wire.cancel()
            synchronized(lock) { sessions.remove(wire) }
        }
    }
}

/** Bounded transport state, separately testable without microphone or speaker hardware. */
internal class VoiceWire(request: Request, factory: VoiceSocketFactory, private val recognition: Boolean) {
    val isRecognition: Boolean get() = recognition
    private val lock = Any()
    private val budget = StreamPcmBudget()
    private val pending = ArrayDeque<ByteArray>()
    private var pendingBytes = 0
    private var ready = false
    private var finishRequested = false
    private var finishSent = false
    @Volatile private var networkDone = false
    @Volatile private var failure: Throwable? = null
    @Volatile private var cancelled = false
    @Volatile var onCancel: () -> Unit = {}
    private val result = CompletableFuture<String>()
    private val events = ArrayBlockingQueue<JSONObject>(3)
    @Volatile private var socket: WebSocket? = null
    init {
    val opened = factory.open(request, object : WebSocketListener() {
        override fun onMessage(webSocket: WebSocket, text: String) {
            try {
                require(text.length <= 180000)
                val packet = JSONObject(text)
                synchronized(lock) {
                    if (cancelled || networkDone) return
                    when (packet.getString("type")) {
                        "ready" -> {
                            check(!ready)
                            ready = true
                            if (recognition) drain(webSocket) else check(events.offer(packet))
                        }
                        "transcript" -> {
                            check(recognition && ready)
                            require(packet.getString("text").length <= 4000)
                            require(packet.get("final") is Boolean)
                            // Interim text cannot execute work; only done can complete this future.
                        }
                        "audio" -> {
                            check(!recognition && ready)
                            check(events.offer(packet)) { "Playback queue exceeded." }
                        }
                        "done" -> {
                            check(ready)
                            if (recognition) {
                                check(finishSent)
                                val textValue = packet.getString("transcript")
                                require(textValue.length <= 4000)
                                result.complete(textValue.trim())
                            } else check(events.offer(packet))
                            networkDone = true
                        }
                        else -> throw IOException("Speech provider unavailable.")
                    }
                }
            } catch (_: Exception) { fail(IOException("Invalid or rejected speech stream.")) }
        }
        override fun onMessage(webSocket: WebSocket, bytes: ByteString) {
            fail(IOException("Unexpected binary speech response."))
        }
        override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
            if (!networkDone) fail(if (code in setOf(4401, 4403)) SpeechAuthorizationException()
                else IOException("Speech stream ended before completion."))
            webSocket.close(code, "")
        }
        override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
            if (!networkDone) fail(if (code in setOf(4401, 4403)) SpeechAuthorizationException()
                else IOException("Speech stream ended before completion."))
        }
        override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
            fail(if (response?.code in setOf(401, 403)) SpeechAuthorizationException()
                else IOException("Speech connection unavailable."))
        }
    })
    synchronized(lock) { socket = opened; if (cancelled) opened.cancel() }
    }
    private fun drain(active: WebSocket) {
        while (pending.isNotEmpty()) {
            check(active.queueSize() <= 128000 && active.send(pending.removeFirst().toByteString()))
        }
        pendingBytes = 0
        if (finishRequested && !finishSent) {
            check(active.send("finish"))
            finishSent = true
        }
    }
    fun pcm(frame: ByteArray) = synchronized(lock) {
        if (cancelled) throw (failure ?: IOException("Speech cancelled."))
        check(recognition && !finishRequested)
        budget.accept(frame)
        if (ready) {
            check(socket!!.queueSize() <= 128000 && socket!!.send(frame.toByteString()))
        } else {
            check(pendingBytes + frame.size <= 128000) { "Speech connection backpressure." }
            pending.addLast(frame.copyOf())
            pendingBytes += frame.size
        }
    }
    fun finishRecognition() = synchronized(lock) {
        if (cancelled) throw (failure ?: IOException("Speech cancelled."))
        check(recognition && !finishRequested && budget.total > 0)
        finishRequested = true
        if (ready) drain(socket!!)
    }
    fun transcript(): String = try { result.get(30, TimeUnit.SECONDS) }
        catch (failure: java.util.concurrent.ExecutionException) { throw (failure.cause ?: failure) }
    fun sendText(text: String) = synchronized(lock) {
        if (cancelled) throw (failure ?: IOException("Speech cancelled."))
        check(!cancelled && socket!!.queueSize() <= 128000 && socket!!.send(text))
    }
    fun credit() = synchronized(lock) {
        if (!networkDone) { check(!cancelled && socket!!.send("next")) }
    }
    fun event(): JSONObject {
        if (cancelled) throw (failure ?: IOException("Speech cancelled."))
        val event = events.poll(15, TimeUnit.SECONDS) ?: throw IOException("Speech response timed out.")
        if (cancelled) throw (failure ?: IOException("Speech cancelled."))
        return event
    }
    private fun fail(error: Throwable) {
        synchronized(lock) {
            if (cancelled) return
            failure = error
            result.completeExceptionally(error)
        }
        cancel()
    }
    fun cancel() {
        val stop = synchronized(lock) {
            if (cancelled) false else {
                cancelled = true
                pending.clear(); pendingBytes = 0
                result.completeExceptionally(IOException("Speech cancelled."))
                events.offer(JSONObject().put("type", "cancelled"))
                true
            }
        }
        if (stop) {
            onCancel()
            socket?.cancel()
        }
    }
}

