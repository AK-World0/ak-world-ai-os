package com.akworld.companion.security

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

data class StoredIdentity(
    val deviceKey: String,
    val deviceId: String?,
    val tenantId: String?,
    val secretPrefix: String?,
    val apiBaseUrl: String,
) {
    val paired: Boolean
        get() = !deviceId.isNullOrBlank() && !tenantId.isNullOrBlank() && !secretPrefix.isNullOrBlank()
}

class SecureIdentityStore(context: Context) {
    private val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun readIdentity(): StoredIdentity {
        val deviceKey = prefs.getString(KEY_DEVICE_KEY, null)
            ?: UUID.randomUUID().toString().also {
                prefs.edit().putString(KEY_DEVICE_KEY, it).apply()
            }
        return StoredIdentity(
            deviceKey = deviceKey,
            deviceId = prefs.getString(KEY_DEVICE_ID, null),
            tenantId = prefs.getString(KEY_TENANT_ID, null),
            secretPrefix = prefs.getString(KEY_SECRET_PREFIX, null),
            apiBaseUrl = prefs.getString(KEY_API_BASE_URL, DEFAULT_API_BASE_URL) ?: DEFAULT_API_BASE_URL,
        )
    }

    fun savePairing(
        deviceId: String,
        tenantId: String,
        secretPrefix: String,
        deviceSecret: String,
        apiBaseUrl: String,
    ) {
        saveSecret(deviceSecret)
        prefs.edit()
            .putString(KEY_DEVICE_ID, deviceId)
            .putString(KEY_TENANT_ID, tenantId)
            .putString(KEY_SECRET_PREFIX, secretPrefix)
            .putString(KEY_API_BASE_URL, apiBaseUrl)
            .apply()
    }

    fun loadSecret(): String? {
        val encoded = prefs.getString(KEY_ENCRYPTED_SECRET, null) ?: return null
        return runCatching {
            val raw = Base64.decode(encoded, Base64.NO_WRAP)
            require(raw.size > IV_LENGTH)
            val iv = raw.copyOfRange(0, IV_LENGTH)
            val ciphertext = raw.copyOfRange(IV_LENGTH, raw.size)
            val cipher = Cipher.getInstance(TRANSFORMATION)
            cipher.init(Cipher.DECRYPT_MODE, getOrCreateKey(), GCMParameterSpec(128, iv))
            cipher.doFinal(ciphertext).toString(Charsets.UTF_8)
        }.getOrNull()
    }

    fun clearLocalPairing() {
        prefs.edit()
            .remove(KEY_DEVICE_ID)
            .remove(KEY_TENANT_ID)
            .remove(KEY_SECRET_PREFIX)
            .remove(KEY_ENCRYPTED_SECRET)
            .apply()
    }

    private fun saveSecret(secret: String) {
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey())
        val ciphertext = cipher.doFinal(secret.toByteArray(Charsets.UTF_8))
        val envelope = cipher.iv + ciphertext
        prefs.edit()
            .putString(KEY_ENCRYPTED_SECRET, Base64.encodeToString(envelope, Base64.NO_WRAP))
            .apply()
    }

    private fun getOrCreateKey(): SecretKey {
        val keyStore = KeyStore.getInstance(KEYSTORE).apply { load(null) }
        val existing = keyStore.getKey(KEY_ALIAS, null) as? SecretKey
        if (existing != null) return existing

        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE)
        generator.init(
            KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build(),
        )
        return generator.generateKey()
    }

    companion object {
        private const val PREFS = "ak_world_companion"
        private const val KEY_DEVICE_KEY = "device_key"
        private const val KEY_DEVICE_ID = "device_id"
        private const val KEY_TENANT_ID = "tenant_id"
        private const val KEY_SECRET_PREFIX = "secret_prefix"
        private const val KEY_API_BASE_URL = "api_base_url"
        private const val KEY_ENCRYPTED_SECRET = "encrypted_device_secret"

        private const val DEFAULT_API_BASE_URL = "https://staging.akworldservice.com/api/v1"
        private const val KEYSTORE = "AndroidKeyStore"
        private const val KEY_ALIAS = "ak_world_device_secret_v1"
        private const val TRANSFORMATION = "AES/GCM/NoPadding"
        private const val IV_LENGTH = 12
    }
}
