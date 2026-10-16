package com.akworld.companion.voice

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class VoiceWakeGateTest {
    @Test fun exactNameAtEitherBoundary() {
        for (text in listOf("Astra, calculator kholo", "calculator kholo, Astra!", "hello Astra")) {
            assertTrue(text, VoiceWakeGate.addressed(text, listOf("Astra")))
        }
        assertFalse(VoiceWakeGate.addressed("astral weather", listOf("Astra")))
        assertFalse(VoiceWakeGate.addressed("normal background conversation", listOf("Astra")))
    }
    @Test fun openingCrossScriptName() {
        for (text in listOf("عمران کیلکولیٹر کھولو", "इमरान रिपोर्ट दो", "hey عمران report do")) {
            assertTrue(text, VoiceWakeGate.addressed(text, listOf("Imran")))
        }
        assertTrue(VoiceWakeGate.addressed("अस्ट्रा रिपोर्ट दो", listOf("Astra")))
        assertFalse(VoiceWakeGate.addressed("the customer discussed عمران yesterday", listOf("Imran")))
    }
    @Test fun multiwordNamesAndEmptyConfiguration() {
        assertTrue(VoiceWakeGate.addressed("hello Executive Companion", listOf("Executive Companion")))
        assertFalse(VoiceWakeGate.addressed("ordinary conversation", listOf("", " ", "a")))
    }
}
