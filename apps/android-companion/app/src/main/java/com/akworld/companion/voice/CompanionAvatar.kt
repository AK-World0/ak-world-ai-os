package com.akworld.companion.voice

import android.annotation.SuppressLint
import android.graphics.Color
import android.webkit.CookieManager
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import org.json.JSONObject
import java.io.ByteArrayInputStream

@SuppressLint("SetJavaScriptEnabled")
@Composable
internal fun CompanionAvatar(family: String, state: VoiceVisualState, scale: Int,
                             movement: String, modifier: Modifier = Modifier) {
    val context = LocalContext.current
    var loaded by remember { mutableStateOf(false) }
    val view = remember(context) {
        WebView(context).apply {
            setBackgroundColor(Color.TRANSPARENT)
            settings.javaScriptEnabled = true
            settings.allowFileAccess = false
            settings.allowContentAccess = false
            settings.domStorageEnabled = false
            settings.mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            settings.setSupportMultipleWindows(false)
            settings.mediaPlaybackRequiresUserGesture = true
            CookieManager.getInstance().setAcceptThirdPartyCookies(this, false)
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean = true
                override fun onPageFinished(view: WebView?, url: String?) {
                    loaded = url == AvatarAssetPolicy.ORIGIN + "/avatar/index.html"
                }
                override fun shouldInterceptRequest(view: WebView?, request: WebResourceRequest?): WebResourceResponse {
                    val name = AvatarAssetPolicy.asset(request?.url?.toString().orEmpty())
                    val stream = name?.let { runCatching { context.assets.open(it) }.getOrNull() }
                    if (stream == null) return WebResourceResponse("text/plain", "UTF-8", 403,
                        "Blocked", emptyMap(), ByteArrayInputStream(ByteArray(0)))
                    val mime = when (name?.substringAfterLast('.')) {
                        "html" -> "text/html"; "js", "mjs" -> "application/javascript"
                        "css" -> "text/css"; "json" -> "application/json"
                        "png" -> "image/png"; "jpg", "jpeg" -> "image/jpeg"
                        else -> "application/octet-stream"
                    }
                    return WebResourceResponse(mime, if (mime.startsWith("text/") || mime == "application/javascript") "UTF-8" else null,
                        200, "OK", mapOf("Access-Control-Allow-Origin" to AvatarAssetPolicy.ORIGIN,
                            "X-Content-Type-Options" to "nosniff", "Cache-Control" to "no-store"), stream)
                }
            }
            loadUrl(AvatarAssetPolicy.ORIGIN + "/avatar/index.html")
        }
    }
    DisposableEffect(view) {
        onDispose { loaded = false; view.stopLoading(); view.onPause(); view.removeAllViews(); view.destroy() }
    }
    LaunchedEffect(view, loaded, family, state, scale, movement) {
        if (!loaded) return@LaunchedEffect
        while (isActive) {
            val mouth = VoicePlaybackClock.sample()
            val payload = JSONObject().put("family", family).put("state", state.name.lowercase())
                .put("scale", scale).put("movement", movement).put("level", mouth.level)
                .put("viseme", mouth.viseme?.let { JSONObject(it) } ?: JSONObject.NULL)
            view.evaluateJavascript("window.companionAvatar?.update($payload)", null)
            delay(33)
        }
    }
    AndroidView(factory = { view }, modifier = modifier)
}
