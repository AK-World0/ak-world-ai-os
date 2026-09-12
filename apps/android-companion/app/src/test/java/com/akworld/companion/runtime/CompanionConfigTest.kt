package com.akworld.companion.runtime

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class CompanionConfigTest {
    @Test
    fun stagingHttpsMapsToSecureRealtimeRoute() {
        assertEquals(
            "wss://staging.akworldservice.com/api/v1/device-realtime/connect",
            CompanionConfig.realtimeUrl("https://staging.akworldservice.com/api/v1"),
        )
    }

    @Test
    fun cleartextApiBaseIsRejected() {
        assertThrows(IllegalArgumentException::class.java) {
            CompanionConfig.realtimeUrl("http://staging.akworldservice.com/api/v1")
        }
    }
}
