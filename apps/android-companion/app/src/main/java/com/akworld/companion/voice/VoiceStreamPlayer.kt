package com.akworld.companion.voice

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import java.io.IOException

internal interface PcmStreamSink {
    fun write(pcm: ByteArray)
    fun writeAligned(pcm: ByteArray, alignment: org.json.JSONObject?) { write(pcm) }
    fun finish()
    fun cancel()
}

/** Streams PCM directly to AudioTrack. No temporary audio files. */
internal class AndroidPcmStreamSink : PcmStreamSink {
    private val lock = Any()
    @Volatile private var cancelled = false
    private var track: AudioTrack? = null
    private var frames = 0L
    private val mouth = PcmMouthTimeline()
    private var clockToken = 0L
    private fun active(): AudioTrack = synchronized(lock) {
        if (cancelled) throw IOException("Playback cancelled.")
        track ?: AudioTrack.Builder()
            .setAudioAttributes(AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_ASSISTANT)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            .setAudioFormat(AudioFormat.Builder().setSampleRate(24000)
                .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
            .setBufferSizeInBytes(maxOf(4096, AudioTrack.getMinBufferSize(24000,
                AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT) * 2))
            .setTransferMode(AudioTrack.MODE_STREAM).build().also { track = it
                clockToken = VoicePlaybackClock.attach {
                    val head = it.playbackHeadPosition.toLong() and 0xffffffffL
                    mouth.sample(head)
                }
                it.play() }
    }
    override fun write(pcm: ByteArray) = writeAligned(pcm, null)
    override fun writeAligned(pcm: ByteArray, alignment: org.json.JSONObject?) {
        mouth.append(pcm, alignment)
        val output = active()
        var offset = 0
        while (offset < pcm.size && !cancelled) {
            val written = output.write(pcm, offset, pcm.size - offset, AudioTrack.WRITE_BLOCKING)
            if (written <= 0) throw IOException("PCM playback unavailable.")
            offset += written
            frames += written / 2
        }
        if (cancelled) throw IOException("Playback cancelled.")
    }
    override fun finish() {
        val output = synchronized(lock) { track } ?: return
        val deadline = android.os.SystemClock.elapsedRealtime() + 8000
        while (!cancelled && (output.playbackHeadPosition.toLong() and 0xffffffffL) < frames) {
            if (android.os.SystemClock.elapsedRealtime() >= deadline) throw IOException("Playback drain timed out.")
            Thread.sleep(10)
        }
        if (cancelled) throw IOException("Playback cancelled.")
    }
    override fun cancel() {
        cancelled = true
        VoicePlaybackClock.detach(clockToken)
        val output = synchronized(lock) { track.also { track = null } }
        output?.let { runCatching { it.pause() }; runCatching { it.flush() }; runCatching { it.release() } }
    }
}

