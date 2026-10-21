package com.akworld.companion.voice

import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.media.audiofx.NoiseSuppressor
import java.io.ByteArrayOutputStream
import java.util.ArrayDeque
import kotlin.math.sqrt

class PcmRecorder {
    private val cancellation = java.util.concurrent.atomic.AtomicLong()
    @Volatile
    private var cancelRequested = false

    @Volatile
    private var recorder: AudioRecord? = null

    fun cancel() {
        cancellation.incrementAndGet()
        cancelRequested = true
        runCatching { recorder?.stop() }
    }

    fun captureUtterance(valid: () -> Boolean = { true }): ByteArray = capture(null, null, valid, { false }).first

    fun captureStreaming(onStart: () -> Unit, onFrame: (ByteArray) -> Unit, valid: () -> Boolean, playbackActive: () -> Boolean = { false }): Boolean =
        capture(onStart, onFrame, valid, playbackActive).second

    private fun capture(onStart: (() -> Unit)?, onFrame: ((ByteArray) -> Unit)?, valid: () -> Boolean, playbackActive: () -> Boolean): Pair<ByteArray, Boolean> {
        val token = cancellation.get()
        cancelRequested = false
        if (!valid() || token != cancellation.get()) return Pair(ByteArray(0), false)

        val min = AudioRecord.getMinBufferSize(
            SAMPLE_RATE,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
        )
        require(min > 0) { "Microphone audio format is unavailable." }

        val active = AudioRecord(
            MediaRecorder.AudioSource.VOICE_COMMUNICATION,
            SAMPLE_RATE,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
            maxOf(min * 2, 4096),
        )
        recorder = active
        val echo = runCatching {
            if (AcousticEchoCanceler.isAvailable()) AcousticEchoCanceler.create(active.audioSessionId)?.also { it.setEnabled(true) } else null
        }.getOrNull()
        val suppressor = runCatching {
            if (NoiseSuppressor.isAvailable()) NoiseSuppressor.create(active.audioSessionId)?.also { it.setEnabled(true) } else null
        }.getOrNull()

        val buffer = ByteArray(maxOf(min, 2048))
        val output = ByteArrayOutputStream()
        var emitted = 0
        fun emit(data: ByteArray, length: Int) {
            var offset = 0
            val available = minOf(length - length % 2, MAX_BYTES - emitted)
            while (offset < available) {
                val size = minOf(6400, available - offset)
                if (onFrame == null) output.write(data, offset, size)
                else onFrame(data.copyOfRange(offset, offset + size))
                emitted += size
                offset += size
            }
        }
        val preRoll = ArrayDeque<ByteArray>()
        var noiseFloor = 0.008
        var loudFrames = 0
        var speechStarted = false
        var speechStartedAt = 0L
        var lastLoudAt = 0L
        val captureStartedAt = System.currentTimeMillis()

        try {
            if (!valid() || token != cancellation.get()) return Pair(ByteArray(0), false)
            active.startRecording()

            while (!cancelRequested && valid() && token == cancellation.get() &&
                System.currentTimeMillis() - captureStartedAt < MAX_WAIT_MS
            ) {
                val n = active.read(buffer, 0, buffer.size)
                if (n < 0 && !cancelRequested) throw java.io.IOException("Microphone capture unavailable.")
                if (n <= 0) continue

                val now = System.currentTimeMillis()
                val rms = rms(buffer, n)
                val playing = playbackActive()
                val threshold = if (playing) maxOf(0.075, noiseFloor * 9) else maxOf(MIN_THRESHOLD, noiseFloor * 2.8)
                val loud = rms > threshold

                if (!speechStarted) {
                    noiseFloor = (noiseFloor * 0.985 + rms * 0.015)
                        .coerceIn(0.003, 0.02)

                    preRoll.addLast(buffer.copyOf(n))
                    while (preRoll.size > PRE_ROLL_BUFFERS) preRoll.removeFirst()

                    loudFrames = if (loud) loudFrames + 1 else 0
                    if (loudFrames >= (if (playing) 8 else START_LOUD_FRAMES)) {
                        speechStarted = true
                        speechStartedAt = now
                        lastLoudAt = now
                        onStart?.invoke()
                        preRoll.forEach { emit(it, it.size) }
                        preRoll.clear()
                    }
                    continue
                }

                emit(buffer, n)
                if (emitted >= MAX_BYTES) break
                if (loud) lastLoudAt = now

                val speechDuration = now - speechStartedAt
                val silenceDuration = now - lastLoudAt

                if ((speechDuration >= MIN_SPEECH_MS && silenceDuration >= END_SILENCE_MS) ||
                    speechDuration >= MAX_UTTERANCE_MS
                ) {
                    break
                }
            }
        } finally {
            runCatching { active.stop() }
            runCatching { echo?.release() }; runCatching { suppressor?.release() }
            active.release()
            recorder = null
        }

        val captured = speechStarted && !cancelRequested && valid() && token == cancellation.get() && emitted > 0
        return Pair(if (captured && onFrame == null) output.toByteArray() else ByteArray(0), captured)
    }

    private fun rms(data: ByteArray, length: Int): Double {
        var sum = 0.0
        var count = 0
        var i = 0
        while (i + 1 < length) {
            val low = data[i].toInt() and 0xFF
            val high = data[i + 1].toInt()
            val sample = ((high shl 8) or low).toShort().toInt()
            val normalized = sample / 32768.0
            sum += normalized * normalized
            count += 1
            i += 2
        }
        return if (count == 0) 0.0 else sqrt(sum / count)
    }

    companion object {
        private const val SAMPLE_RATE = 16000
        private const val PRE_ROLL_BUFFERS = 10
        private const val START_LOUD_FRAMES = 3
        private const val MIN_THRESHOLD = 0.018
        private const val MIN_SPEECH_MS = 350L
        private const val END_SILENCE_MS = 900L
        private const val MAX_UTTERANCE_MS = 16_000L
        private const val MAX_WAIT_MS = 30_000L
        private const val MAX_BYTES = 512_000
    }
}

