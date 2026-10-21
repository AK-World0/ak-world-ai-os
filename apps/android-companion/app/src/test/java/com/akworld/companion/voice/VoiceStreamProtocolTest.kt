package com.akworld.companion.voice

import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.util.Base64

class VoiceStreamProtocolTest {
    private class Socket : WebSocket {
        val sent = mutableListOf<Any>()
        var cancelled = false
        var onText: ((String) -> Unit)? = null
        override fun request(): Request = Request.Builder().url("https://fixture.invalid/api/v1/device-voice/stream").build()
        override fun queueSize(): Long = 0
        override fun send(text: String): Boolean { sent.add(text); onText?.invoke(text); return true }
        override fun send(bytes: ByteString): Boolean { sent.add(bytes); return true }
        override fun close(code: Int, reason: String?): Boolean = true
        override fun cancel() { cancelled = true }
    }
    private class Fixture(val recognition: Boolean = true) {
        val socket = Socket()
        lateinit var listener: WebSocketListener
        val wire = VoiceWire(socket.request(), VoiceSocketFactory { _, callback -> listener = callback; socket }, recognition)
        fun packet(text: String) = listener.onMessage(socket, text)
        fun ready() = packet("""{"type":"ready"}""")
    }
    @Test fun frames_go_before_finish_and_only_done_can_return_transcript() {
        val f = Fixture()
        f.wire.pcm(byteArrayOf(1, 0))
        assertTrue(f.socket.sent.isEmpty())
        f.ready()
        assertEquals(1, f.socket.sent.size)
        assertTrue(f.socket.sent.first() is ByteString)
        f.packet("""{"type":"transcript","text":"owner","final":false}""")
        assertEquals(1, f.socket.sent.size)
        f.wire.finishRecognition()
        assertEquals("finish", f.socket.sent.last())
        f.packet("""{"type":"done","transcript":"owner"}""")
        assertEquals("owner", f.wire.transcript())
        f.wire.cancel()
    }
    @Test fun ready_after_capture_flushes_frames_before_finish() {
        val f = Fixture()
        f.wire.pcm(byteArrayOf(0, 0))
        f.wire.finishRecognition()
        f.ready()
        assertTrue(f.socket.sent[0] is ByteString)
        assertEquals("finish", f.socket.sent[1])
    }
    @Test fun premature_done_is_rejected() {
        val f = Fixture()
        f.ready()
        f.packet("""{"type":"done","transcript":"must not execute"}""")
        assertTrue(f.socket.cancelled)
        assertThrows(Exception::class.java) { f.wire.transcript() }
    }
    @Test fun cancellation_prevents_further_pcm_or_completion() {
        val f = Fixture()
        f.wire.cancel()
        assertThrows(Exception::class.java) { f.wire.pcm(byteArrayOf(0, 0)) }
        assertThrows(Exception::class.java) { f.wire.transcript() }
        assertTrue(f.socket.sent.isEmpty())
    }
    @Test fun permission_close_is_not_a_successful_or_empty_transcript() {
        val f = Fixture()
        f.listener.onClosing(f.socket, 4403, "private provider text")
        assertThrows(SpeechAuthorizationException::class.java) { f.wire.transcript() }
        assertThrows(SpeechAuthorizationException::class.java) { f.wire.pcm(byteArrayOf(0, 0)) }
    }
    @Test fun pre_ready_buffer_and_whole_utterance_are_bounded() {
        val f = Fixture()
        repeat(20) { f.wire.pcm(ByteArray(6400)) }
        assertThrows(Exception::class.java) { f.wire.pcm(ByteArray(6400)) }
        f.wire.cancel()
        val budget = StreamPcmBudget()
        repeat(80) { budget.accept(ByteArray(6400)) }
        assertThrows(IllegalArgumentException::class.java) { budget.accept(byteArrayOf(0, 0)) }
        assertThrows(IllegalArgumentException::class.java) { StreamPcmBudget().accept(byteArrayOf(1)) }
    }
    @Test fun malformed_and_oversized_provider_frames_cancel_transport() {
        for (text in listOf("{", "x".repeat(180001), """{"type":"error","detail":"private"}""")) {
            val f = Fixture()
            f.packet(text)
            assertTrue(f.socket.cancelled)
        }
    }
    @Test fun secrets_stay_in_header_and_insecure_or_credentialled_endpoints_are_rejected() {
        val request = voiceStreamRequest("https://fixture.invalid:8443/api/v1", "fixture-secret", "stream", "ur-IN")
        assertFalse(request.url.toString().contains("fixture-secret"))
        assertEquals("fixture-secret", request.header("X-AK-Device-Secret"))
        assertEquals("/api/v1/device-voice/stream", request.url.encodedPath)
        for (base in listOf("http://fixture.invalid", "https://user:pass@fixture.invalid", "https://fixture.invalid?token=x")) {
            assertThrows(IllegalArgumentException::class.java) { voiceStreamRequest(base, "secret", "stream", "ur-IN") }
        }
    }
    @Test fun completed_tts_allows_last_audio_to_drain_without_sending_credit_after_eof() {
        val f = Fixture(false)
        f.ready()
        assertEquals("ready", f.wire.event().getString("type"))
        f.packet("""{"type":"audio","mime_type":"audio/wav","audio_base64":"fixture"}""")
        f.packet("""{"type":"done"}""")
        f.listener.onClosing(f.socket, 1000, "")
        assertEquals("audio", f.wire.event().getString("type"))
        f.wire.credit()
        assertTrue(f.socket.sent.isEmpty())
        assertEquals("done", f.wire.event().getString("type"))
        f.wire.cancel()
    }
    @Test fun unexpected_tts_burst_is_bounded() {
        val f = Fixture(false)
        f.ready()
        repeat(4) { f.packet("""{"type":"audio","mime_type":"audio/wav","audio_base64":"fixture"}""") }
        assertTrue(f.socket.cancelled)
    }
    @Test fun wav_requires_real_24khz_mono_pcm_and_bounded_payload() {
        val buffer = java.nio.ByteBuffer.allocate(48).order(java.nio.ByteOrder.LITTLE_ENDIAN)
        buffer.put("RIFF".toByteArray()).putInt(40).put("WAVEfmt ".toByteArray()).putInt(16)
        buffer.putShort(1).putShort(1).putInt(24000).putInt(48000).putShort(2).putShort(16)
        buffer.put("data".toByteArray()).putInt(4).putInt(0)
        val wav = buffer.array()
        assertEquals(4, StreamWav.pcm(wav).size)
        val wrong = wav.copyOf()
        java.nio.ByteBuffer.wrap(wrong).order(java.nio.ByteOrder.LITTLE_ENDIAN).putInt(24, 16000)
        assertThrows(IllegalArgumentException::class.java) { StreamWav.pcm(wrong) }
        assertThrows(IllegalArgumentException::class.java) { StreamWav.pcm(ByteArray(96046)) }
    }

    private fun wav(): ByteArray {
        val buffer = java.nio.ByteBuffer.allocate(48).order(java.nio.ByteOrder.LITTLE_ENDIAN)
        buffer.put("RIFF".toByteArray()).putInt(40).put("WAVEfmt ".toByteArray()).putInt(16)
        buffer.putShort(1).putShort(1).putInt(24000).putInt(48000).putShort(2).putShort(16)
        buffer.put("data".toByteArray()).putInt(4).putInt(0)
        return buffer.array()
    }
    @Test fun tts_plays_first_pcm_before_provider_finishes_and_drains_before_returning() {
        val events = mutableListOf<String>()
        val socket = Socket()
        lateinit var listener: WebSocketListener
        var credits = 0
        val audio = JSONObject().put("type", "audio").put("mime_type", "audio/wav")
            .put("audio_base64", Base64.getEncoder().encodeToString(wav())).toString()
        socket.onText = { text ->
            if (text == "next") {
                credits++
                if (credits <= 2) listener.onMessage(socket, audio)
                else { events.add("provider_done"); listener.onMessage(socket, """{"type":"done"}""") }
            } else listener.onMessage(socket, """{"type":"ready"}""")
        }
        val sink = object : PcmStreamSink {
            override fun write(pcm: ByteArray) { assertEquals(4, pcm.size); events.add("play") }
            override fun finish() { events.add("drained") }
            override fun cancel() { events.add("cancel") }
        }
        val api = VoiceStreamingApi(VoiceSocketFactory { _, callback -> listener = callback; socket }, { sink })
        val identity = com.akworld.companion.security.StoredIdentity("key", "device", "tenant", "prefix",
            "https://fixture.invalid/api/v1")
        api.speak(identity, "fixture-secret", "Owner words", "en") { true }
        assertTrue(events.indexOf("play") < events.indexOf("provider_done"))
        assertTrue(events.indexOf("drained") > events.lastIndexOf("play"))
        assertTrue(socket.cancelled)
    }
    @Test fun stop_closes_waiting_socket_and_playback_without_waiting_for_provider_eof() {
        val ready = java.util.concurrent.CountDownLatch(1)
        val socket = Socket()
        lateinit var listener: WebSocketListener
        val cancelled = java.util.concurrent.atomic.AtomicBoolean()
        socket.onText = { text ->
            if (text == "next") ready.countDown()
            else listener.onMessage(socket, """{"type":"ready"}""")
        }
        val sink = object : PcmStreamSink {
            override fun write(pcm: ByteArray) { fail("Cancelled stream must not play.") }
            override fun finish() { fail("Cancelled stream must not claim drain.") }
            override fun cancel() { cancelled.set(true) }
        }
        val api = VoiceStreamingApi(VoiceSocketFactory { _, callback -> listener = callback; socket }, { sink })
        val identity = com.akworld.companion.security.StoredIdentity("key", "device", "tenant", "prefix",
            "https://fixture.invalid/api/v1")
        val executor = java.util.concurrent.Executors.newSingleThreadExecutor()
        try {
            val result = executor.submit { api.speak(identity, "secret", "Owner words", "en") { true } }
            assertTrue(ready.await(2, java.util.concurrent.TimeUnit.SECONDS))
            api.cancelAll()
            assertThrows(java.util.concurrent.ExecutionException::class.java) { result.get(2, java.util.concurrent.TimeUnit.SECONDS) }
            assertTrue(cancelled.get() && socket.cancelled)
        } finally { executor.shutdownNow() }
    }

    @Test fun long_speech_chunks_preserve_all_text_and_unicode_boundaries() {
        val text = "Owner report ".repeat(100) + "😀".repeat(400)
        val parts = speechTextChunks(text)
        assertEquals(text, parts.joinToString(""))
        assertTrue(parts.all { it.length <= 256 && !Character.isHighSurrogate(it.last()) })
        assertThrows(IllegalArgumentException::class.java) { speechTextChunks("x".repeat(16001)) }
    }
    @Test fun barge_in_closes_only_playback_and_rejects_stale_playback_epoch() {
        val sockets = mutableListOf<Socket>()
        val api = VoiceStreamingApi(VoiceSocketFactory { _, _ -> Socket().also { sockets.add(it) } })
        val identity = com.akworld.companion.security.StoredIdentity("key", "device", "tenant", "prefix", "https://fixture.invalid/api/v1")
        val open = VoiceStreamingApi::class.java.declaredMethods.single { it.name == "open" }
        open.isAccessible = true
        open.invoke(api, identity, "secret", "stream", "en-US", 0L, null)
        open.invoke(api, identity, "secret", "synthesize/stream", null, 0L, 0L)
        api.cancelPlayback()
        assertFalse(sockets[0].cancelled)
        assertTrue(sockets[1].cancelled)
        val failure = assertThrows(java.lang.reflect.InvocationTargetException::class.java) {
            open.invoke(api, identity, "secret", "synthesize/stream", null, 0L, 0L)
        }
        assertTrue(failure.cause is IllegalStateException)
        api.cancelAll();assertTrue(sockets[0].cancelled)
    }
}

