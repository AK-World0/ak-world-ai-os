package com.akworld.companion.voice

import org.json.JSONObject
import java.util.ArrayDeque
import kotlin.math.sqrt

internal data class MouthSample(val level: Double = 0.0, val viseme: Map<String, Double>? = emptyMap())
internal data class MouthCue(val start: Double, val end: Double, val value: String)

/** The clock is AudioTrack's rendered frame position, never packet arrival time. */
internal class PcmMouthTimeline {
    private data class Block(val start: Long, val frames: Int, val rms: DoubleArray, val cues: List<MouthCue>?)
    private val blocks = ArrayDeque<Block>()
    private var end = 0L
    @Synchronized fun append(pcm: ByteArray, alignment: JSONObject?) {
        require(pcm.isNotEmpty() && pcm.size % 2 == 0)
        val frames = pcm.size / 2
        require(end + frames <= 24000L * 120)
        val levels = DoubleArray((frames + 479) / 480) { index ->
            var total = 0.0
            val first = index * 480; val last = minOf(first + 480, frames)
            for (frame in first until last) {
                val sample = ((pcm[frame * 2 + 1].toInt() shl 8) or (pcm[frame * 2].toInt() and 255)).toShort().toDouble() / 32768.0
                total += sample * sample
            }
            (sqrt(total / (last - first)) * 5).coerceIn(0.0, 1.0)
        }
        blocks.addLast(Block(end, frames, levels, cues(alignment, frames / 24000.0)))
        end += frames
    }
    @Synchronized fun sample(frame: Long): MouthSample {
        if (frame < 0) return MouthSample()
        while (blocks.size > 1 && frame >= blocks.first().start + blocks.first().frames) blocks.removeFirst()
        val block = blocks.firstOrNull() ?: return MouthSample()
        val offset = frame - block.start
        if (offset < 0 || offset >= block.frames) return MouthSample()
        val cue = block.cues?.firstOrNull { offset / 24000.0 >= it.start && offset / 24000.0 < it.end }
        return MouthSample(block.rms[(offset / 480).toInt()], if (block.cues == null) null else shapes[cue?.value] ?: emptyMap())
    }
    private fun cues(value: JSONObject?, duration: Double): List<MouthCue>? = runCatching {
        if (value?.optBoolean("available") != true || value.optString("source") != "rhubarb_phonetic_audio") return null
        val array = value.getJSONArray("mouth_cues")
        require(array.length() <= 4096)
        var previous = 0.0
        List(array.length()) { index ->
            val cue = array.getJSONObject(index)
            val start = cue.getDouble("start"); val end = cue.getDouble("end"); val shape = cue.getString("value")
            require(start.isFinite() && end.isFinite() && start >= previous && end > start && end <= duration + 0.05 && shape in shapes)
            previous = end; MouthCue(start, end, shape)
        }
    }.getOrNull()
    companion object {
        private val shapes = mapOf("A" to mapOf("aa" to 0.0), "B" to mapOf("ih" to 0.55),
            "C" to mapOf("aa" to 0.55, "ee" to 0.25), "D" to mapOf("aa" to 0.95),
            "E" to mapOf("oh" to 0.8), "F" to mapOf("ou" to 0.85), "G" to mapOf("ih" to 0.25),
            "H" to mapOf("aa" to 0.2), "X" to emptyMap())
    }
}

internal object VoicePlaybackClock {
    private var epoch = 0L
    private var clock: (() -> MouthSample)? = null
    @Synchronized fun attach(value: () -> MouthSample): Long { epoch++; clock = value; return epoch }
    @Synchronized fun detach(token: Long) { if (token == epoch) { clock = null; epoch++ } }
    @Synchronized fun isPlaying(): Boolean = clock != null
    @Synchronized fun sample(): MouthSample = runCatching { clock?.invoke() ?: MouthSample() }.getOrDefault(MouthSample())
}
