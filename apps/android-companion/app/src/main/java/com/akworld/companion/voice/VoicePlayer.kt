package com.akworld.companion.voice

import android.content.Context
import android.media.MediaPlayer
import android.util.Base64
import java.io.File
import kotlin.coroutines.resume
import kotlinx.coroutines.suspendCancellableCoroutine

object VoicePlayer {
    private val lock = Any()
    private var current: MediaPlayer? = null
    private var currentFile: File? = null
    private var currentFinish: (() -> Unit)? = null

    suspend fun play(context: Context, base64: String) {
        if (base64.isBlank()) return

        suspendCancellableCoroutine { continuation ->
            val file = File.createTempFile("ak-voice-", ".mp3", context.cacheDir)
            file.writeBytes(Base64.decode(base64, Base64.DEFAULT))
            val player = MediaPlayer()

            synchronized(lock) {
                stopLocked()
                current = player
                currentFile = file
            }

            val finished = java.util.concurrent.atomic.AtomicBoolean()
            fun finish() {
                if (!finished.compareAndSet(false, true)) return
                synchronized(lock) {
                    if (current === player) {
                        runCatching { player.release() }
                        current = null
                        currentFinish = null
                        currentFile?.delete()
                        currentFile = null
                    }
                }
                if (continuation.isActive) continuation.resume(Unit)
            }

            synchronized(lock) { if (current === player) currentFinish = { finish() } }
            player.setOnCompletionListener { finish() }
            player.setOnErrorListener { _, _, _ -> finish(); true }

            continuation.invokeOnCancellation {
                synchronized(lock) {
                    if (current === player) stopLocked()
                }
            }

            runCatching {
                player.setDataSource(file.absolutePath)
                player.prepare()
                player.start()
            }.onFailure {
                finish()
            }
        }
    }

    fun stop() {
        synchronized(lock) { stopLocked() }
    }

    private fun stopLocked() {
        val complete = currentFinish
        currentFinish = null
        current?.let { player ->
            runCatching { player.stop() }
            runCatching { player.release() }
        }
        current = null
        currentFile?.delete()
        currentFile = null
        complete?.invoke()
    }
}

