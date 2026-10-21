package com.akworld.companion.voice

import java.net.URI

internal object AvatarAssetPolicy {
    const val ORIGIN = "https://companion-avatar.invalid"
    fun asset(url: String): String? = runCatching {
        val uri = URI(url)
        val path = uri.rawPath ?: return null
        if (uri.scheme != "https" || uri.host != "companion-avatar.invalid" || uri.port != -1 ||
            uri.rawUserInfo != null || uri.rawQuery != null || uri.rawFragment != null ||
            !path.startsWith("/avatar/") || !path.matches(Regex("[A-Za-z0-9_./-]+")) ||
            path.split('/').any { it == ".." || it == "." } || path.endsWith('/')) return null
        path.removePrefix("/")
    }.getOrNull()
}
