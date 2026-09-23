package com.akworld.companion.voice

import android.content.Context
import android.media.MediaPlayer
import android.util.Base64
import java.io.File

object VoicePlayer {
    fun play(context: Context, base64: String, onDone: () -> Unit) {
        if (base64.isBlank()) { onDone(); return }
        val file = File.createTempFile("ak-voice-", ".mp3", context.cacheDir)
        file.writeBytes(Base64.decode(base64, Base64.DEFAULT))
        val player = MediaPlayer()
        player.setDataSource(file.absolutePath)
        player.setOnCompletionListener { it.release(); file.delete(); onDone() }
        player.setOnErrorListener { p, _, _ -> p.release(); file.delete(); onDone(); true }
        player.prepare(); player.start()
    }
}
