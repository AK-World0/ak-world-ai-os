package com.akworld.companion.voice

/** Provider-compatible signed 16-bit mono PCM; no unbounded utterance buffering. */
internal class StreamPcmBudget {
    var total: Int = 0
        private set
    fun accept(frame: ByteArray) {
        require(frame.isNotEmpty() && frame.size % 2 == 0 && frame.size <= 6400) { "Invalid PCM frame." }
        require(total + frame.size <= 512000) { "Speech exceeds sixteen seconds." }
        total += frame.size
    }
}

internal object StreamWav {
    fun pcm(bytes: ByteArray): ByteArray {
        require(bytes.size in 44..96044)
        val data = java.nio.ByteBuffer.wrap(bytes).order(java.nio.ByteOrder.LITTLE_ENDIAN)
        fun tag(offset: Int) = String(bytes, offset, 4, Charsets.US_ASCII)
        require(tag(0) == "RIFF" && tag(8) == "WAVE" && data.getInt(4) == bytes.size - 8)
        var position = 12
        var format = false
        var pcm: ByteArray? = null
        while (position + 8 <= bytes.size) {
            val size = data.getInt(position + 4)
            require(size >= 0 && size <= bytes.size - position - 8)
            when (tag(position)) {
                "fmt " -> {
                    require(!format && size >= 16)
                    require(data.getShort(position + 8).toInt() == 1 &&
                        data.getShort(position + 10).toInt() == 1 &&
                        data.getInt(position + 12) == 24000 &&
                        data.getInt(position + 16) == 48000 &&
                        data.getShort(position + 20).toInt() == 2 &&
                        data.getShort(position + 22).toInt() == 16)
                    format = true
                }
                "data" -> {
                    require(pcm == null && size > 0 && size % 2 == 0 && size <= 96000)
                    pcm = bytes.copyOfRange(position + 8, position + 8 + size)
                }
            }
            position += 8 + size + size % 2
        }
        require(position == bytes.size && format && pcm != null)
        return pcm
    }
}

internal fun speechTextChunks(text: String): List<String> {
    require(text.isNotBlank() && text.length <= 16000)
    val result = mutableListOf<String>()
    var offset = 0
    while (offset < text.length) {
        var end = minOf(offset + 256, text.length)
        if (end < text.length) {
            if (Character.isHighSurrogate(text[end - 1])) end--
            val space = text.lastIndexOf(' ', end - 1)
            if (space >= offset + 128) end = space + 1
        }
        result.add(text.substring(offset, end))
        offset = end
    }
    return result
}
