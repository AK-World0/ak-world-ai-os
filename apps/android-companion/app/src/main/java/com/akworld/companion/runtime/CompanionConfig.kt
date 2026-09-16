package com.akworld.companion.runtime

object CompanionConfig {
    const val APP_NAME = "AK World Executive Companion"
    const val APP_VERSION = "0.1.0"
    const val DEFAULT_API_BASE_URL = "https://staging.akworldservice.com/api/v1"

    fun realtimeUrl(apiBaseUrl: String = DEFAULT_API_BASE_URL): String {
        require(apiBaseUrl.startsWith("https://")) { "Android Companion requires HTTPS/WSS." }
        return "wss://" + apiBaseUrl.removePrefix("https://").trimEnd('/') + "/device-realtime/connect"
    }
}
