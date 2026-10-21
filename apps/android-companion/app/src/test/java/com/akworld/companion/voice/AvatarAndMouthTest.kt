package com.akworld.companion.voice

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class AvatarAndMouthTest {
    @Test fun avatarOriginCannotReadFilesCredentialsOrNetwork() {
        assertEquals("avatar/assets/avatar.js", AvatarAssetPolicy.asset("https://companion-avatar.invalid/avatar/assets/avatar.js"))
        for (url in listOf("file:///data/secrets", "https://api.openai.com/avatar/a.js",
            "https://companion-avatar.invalid/avatar/../secrets", "https://companion-avatar.invalid/avatar/%2e%2e/secrets",
            "https://user:secret@companion-avatar.invalid/avatar/a.js", "https://companion-avatar.invalid:8443/avatar/a.js",
            "https://companion-avatar.invalid/avatar/a.js?token=secret", "https://companion-avatar.invalid/avatar/a.js#secret")) assertNull(url, AvatarAssetPolicy.asset(url))
    }
    private fun alignment(shape: String) = JSONObject("""{"available":true,"source":"rhubarb_phonetic_audio","mouth_cues":[{"start":0.0,"end":0.1,"value":"$shape"}]}""")
    @Test fun phonemesFollowRenderedFramesAcrossPacketsAndStopAtAudioEnd() {
        val timeline = PcmMouthTimeline()
        val pcm = ByteArray(4800) { if (it % 2 == 0) 0 else 30 }
        timeline.append(pcm, alignment("D"));timeline.append(pcm, alignment("F"))
        assertEquals(.95, timeline.sample(0).viseme!!["aa"]!!, .0001)
        assertEquals(.95, timeline.sample(2399).viseme!!["aa"]!!, .0001)
        assertEquals(.85, timeline.sample(2400).viseme!!["ou"]!!, .0001)
        assertEquals(0.0, timeline.sample(4800).level, .0001)
        assertTrue(timeline.sample(4800).viseme!!.isEmpty())
    }
    @Test fun malformedPhonemesDoNotMasqueradeAsRecognizedSpeech() {
        val timeline=PcmMouthTimeline();timeline.append(ByteArray(4800),alignment("UNKNOWN"))
        assertNull(timeline.sample(10).viseme)
    }
    @Test fun oldPlaybackCannotDetachNewAudioClock() {
        val first=VoicePlaybackClock.attach { MouthSample(.1) }
        val second=VoicePlaybackClock.attach { MouthSample(.8) }
        VoicePlaybackClock.detach(first)
        assertEquals(.8,VoicePlaybackClock.sample().level,.0001)
        VoicePlaybackClock.detach(second)
        assertFalse(VoicePlaybackClock.isPlaying());assertEquals(0.0,VoicePlaybackClock.sample().level,.0001)
    }
}
