package com.bluye.bluye_android

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Hardware/Android Keystore-backed encrypted credential storage for owner-supplied
 * API keys (e.g., OPENROUTESERVICE_API_KEY and later Gemini API keys).
 *
 * Values are encrypted using AES/GCM/NoPadding under an AndroidKeyStore key so
 * no plaintext secrets need to be bundled in the APK or committed to Git.
 */
class CredentialStore(context: Context) : MethodChannel.MethodCallHandler {

    companion object {
        const val METHOD_CHANNEL = "bluye/credentials"
        private const val KEYSTORE_PROVIDER = "AndroidKeyStore"
        private const val KEY_ALIAS = "bluye_credential_master_key_v1"
        private const val PREFS_NAME = "bluye_encrypted_credentials_v1"
        private const val CIPHER_TRANSFORM = "AES/GCM/NoPadding"
        private const val GCM_TAG_BITS = 128
        private const val IV_LEN_BYTES = 12
        private const val KEY_PREFIX = "enc_"
    }

    private val prefs = context.applicationContext.getSharedPreferences(
        PREFS_NAME,
        Context.MODE_PRIVATE
    )

    override fun onMethodCall(call: MethodCall, result: MethodChannel.Result) {
        when (call.method) {
            "setSecret" -> {
                val key = call.argument<String>("key")?.trim().orEmpty()
                val value = call.argument<String>("value")?.trim().orEmpty()
                if (key.isEmpty()) {
                    result.error("INVALID_KEY", "Credential key name cannot be empty", null)
                    return
                }
                if (value.isEmpty()) {
                    deleteSecret(key)
                    result.success(true)
                    return
                }
                try {
                    setSecret(key, value)
                    result.success(true)
                } catch (exc: Exception) {
                    result.error("KEYSTORE_WRITE_FAILED", exc.message, null)
                }
            }
            "getSecret" -> {
                val key = call.argument<String>("key")?.trim().orEmpty()
                if (key.isEmpty()) {
                    result.success(null)
                    return
                }
                try {
                    result.success(getSecret(key))
                } catch (exc: Exception) {
                    result.error("KEYSTORE_READ_FAILED", exc.message, null)
                }
            }
            "hasSecret" -> {
                val key = call.argument<String>("key")?.trim().orEmpty()
                result.success(key.isNotEmpty() && prefs.contains("$KEY_PREFIX$key"))
            }
            "deleteSecret" -> {
                val key = call.argument<String>("key")?.trim().orEmpty()
                if (key.isNotEmpty()) {
                    deleteSecret(key)
                }
                result.success(true)
            }
            "listConfiguredKeys" -> {
                val configured = prefs.all.keys
                    .filter { it.startsWith(KEY_PREFIX) }
                    .map { it.removePrefix(KEY_PREFIX) }
                    .sorted()
                result.success(configured)
            }
            else -> result.notImplemented()
        }
    }

    private fun getOrCreateKey(): SecretKey {
        val keyStore = KeyStore.getInstance(KEYSTORE_PROVIDER).apply { load(null) }
        val existing = keyStore.getKey(KEY_ALIAS, null) as? SecretKey
        if (existing != null) {
            return existing
        }
        val keyGenerator = KeyGenerator.getInstance(
            KeyProperties.KEY_ALGORITHM_AES,
            KEYSTORE_PROVIDER
        )
        val spec = KeyGenParameterSpec.Builder(
            KEY_ALIAS,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
        )
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256)
            .setRandomizedEncryptionRequired(true)
            .build()
        keyGenerator.init(spec)
        return keyGenerator.generateKey()
    }

    private fun setSecret(key: String, value: String) {
        val cipher = Cipher.getInstance(CIPHER_TRANSFORM)
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey())
        val iv = cipher.iv
        val ciphertext = cipher.doFinal(value.toByteArray(Charsets.UTF_8))
        val combined = ByteArray(iv.size + ciphertext.size)
        System.arraycopy(iv, 0, combined, 0, iv.size)
        System.arraycopy(ciphertext, 0, combined, iv.size, ciphertext.size)
        val encoded = Base64.encodeToString(combined, Base64.NO_WRAP)
        prefs.edit().putString("$KEY_PREFIX$key", encoded).apply()
    }

    private fun getSecret(key: String): String? {
        val encoded = prefs.getString("$KEY_PREFIX$key", null) ?: return null
        val combined = Base64.decode(encoded, Base64.NO_WRAP)
        if (combined.size <= IV_LEN_BYTES) {
            return null
        }
        val iv = combined.copyOfRange(0, IV_LEN_BYTES)
        val ciphertext = combined.copyOfRange(IV_LEN_BYTES, combined.size)
        val cipher = Cipher.getInstance(CIPHER_TRANSFORM)
        cipher.init(
            Cipher.DECRYPT_MODE,
            getOrCreateKey(),
            GCMParameterSpec(GCM_TAG_BITS, iv)
        )
        val plaintext = cipher.doFinal(ciphertext)
        return String(plaintext, Charsets.UTF_8)
    }

    private fun deleteSecret(key: String) {
        prefs.edit().remove("$KEY_PREFIX$key").apply()
    }
}
