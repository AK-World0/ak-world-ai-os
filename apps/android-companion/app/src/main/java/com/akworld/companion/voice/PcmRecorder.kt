package com.akworld.companion.voice

import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import java.io.ByteArrayOutputStream
import java.util.concurrent.atomic.AtomicBoolean

class PcmRecorder {
    private val recording = AtomicBoolean(false)
    private var recorder: AudioRecord? = null
    private var thread: Thread? = null
    private val output = ByteArrayOutputStream()

    fun start() {
        if (recording.get()) return
        output.reset()
        val min = AudioRecord.getMinBufferSize(16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        require(min > 0) { "Microphone audio format is unavailable." }
        val r = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, 16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, maxOf(min * 2, 4096))
        recorder = r
        recording.set(true)
        r.startRecording()
        thread = Thread {
            val buffer = ByteArray(maxOf(min, 2048))
            while (recording.get()) {
                val n = r.read(buffer, 0, buffer.size)
                if (n > 0 && output.size() < 6_000_000) output.write(buffer, 0, n)
            }
        }.apply { name = "ak-voice-recorder"; start() }
    }

    fun stop(): ByteArray {
        if (!recording.getAndSet(false)) return ByteArray(0)
        runCatching { recorder?.stop() }
        runCatching { thread?.join(1200) }
        recorder?.release(); recorder = null; thread = null
        return output.toByteArray()
    }
}
