package com.akworld.companion.push

import android.content.Context
import com.akworld.companion.runtime.CompanionConfig
import com.akworld.companion.security.SecureIdentityStore
import com.google.firebase.messaging.FirebaseMessaging
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

object PushApi {
    private val executor = Executors.newSingleThreadExecutor()
    private val client = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(20, TimeUnit.SECONDS)
        .build()
    private val jsonMedia = "application/json; charset=utf-8".toMediaType()

    fun registerCurrentToken(context: Context) {
        val appContext = context.applicationContext
        val store = SecureIdentityStore(appContext)
        val identity = store.readIdentity()
        val secret = store.loadSecret()
        if (!identity.paired || secret.isNullOrBlank()) return

        FirebaseMessaging.getInstance().token.addOnCompleteListener { task ->
            val token = task.result?.trim().orEmpty()
            if (!task.isSuccessful || token.isBlank()) return@addOnCompleteListener
            registerToken(appContext, token)
        }
    }

    fun registerToken(context: Context, token: String) {
        val appContext = context.applicationContext
        executor.execute {
            val store = SecureIdentityStore(appContext)
            val identity = store.readIdentity()
            val secret = store.loadSecret()
            if (!identity.paired || secret.isNullOrBlank()) return@execute

            val body = JSONObject()
                .put("provider", "fcm")
                .put("token", token)
                .put("app_version", CompanionConfig.APP_VERSION)

            val request = Request.Builder()
                .url(identity.apiBaseUrl.trimEnd('/') + "/device-push/register")
                .header("Accept", "application/json")
                .header("X-AK-Device-Secret", secret)
                .post(body.toString().toRequestBody(jsonMedia))
                .build()

            runCatching {
                client.newCall(request).execute().use { response ->
                    response.body?.close()
                }
            }
        }
    }

    fun acknowledgeDisplayed(
        context: Context,
        deliveryId: String,
        notificationId: String,
    ) {
        val appContext = context.applicationContext
        executor.execute {
            val store = SecureIdentityStore(appContext)
            val identity = store.readIdentity()
            val secret = store.loadSecret()
            if (!identity.paired || secret.isNullOrBlank()) return@execute

            val body = JSONObject()
                .put("delivery_id", deliveryId)
                .put("notification_id", notificationId)
                .put("displayed", true)
                .put("note", "Android Executive Companion posted the FCM fallback alert.")
                .put("protocol_version", 1)

            val request = Request.Builder()
                .url(identity.apiBaseUrl.trimEnd('/') + "/device-push/ack")
                .header("Accept", "application/json")
                .header("X-AK-Device-Secret", secret)
                .post(body.toString().toRequestBody(jsonMedia))
                .build()

            runCatching {
                client.newCall(request).execute().use { response ->
                    response.body?.close()
                }
            }
        }
    }
}
