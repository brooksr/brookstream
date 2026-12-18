package app.brookstream

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Brookstream's own server (server/ in the repository, usually run with Docker): published files under
 * /files/, records under /api/records/<key>, and the phone's subscriptions become its show list.
 */
class BrookstreamServer(base: String, private val token: String, private val features: Set<String> = emptySet()) : HomeServer {
    private val base = base.trim().trimEnd('/')
    override val label = "your Brookstream server"
    override val takesSubscriptions = true
    /** What the server said it does at the last check (its /api/ping "features"). */
    override val makesAdFree get() = "adfree" in features
    /** The Watch tab: the TMDB list, or at least your own movies and shows. */
    override val hasWatch get() = "watch" in features || "media" in features
    /** Its media library (your own books, music and video), when it has media folders. */
    val mediaUrl: String? get() = "$base/media".takeIf { "media" in features }

    override fun file(path: String) = "$base/files/$path"

    override fun headers() = if (token.isEmpty()) emptyMap() else mapOf("Authorization" to "Bearer $token")

    private fun open(path: String, timeout: Int, method: String = "GET"): HttpURLConnection =
        (URL(base + path).openConnection() as HttpURLConnection).apply {
            connectTimeout = timeout
            readTimeout = timeout * 2
            requestMethod = method
            setRequestProperty("User-Agent", Repo.USER_AGENT)
            headers().forEach { (k, v) -> setRequestProperty(k, v) }
        }

    override fun read(key: String): JSONObject? {
        val c = open("/api/records/$key", 5000)
        try {
            return when (c.responseCode) {
                200 -> JSONObject(c.inputStream.bufferedReader().readText()).optJSONObject("data") ?: JSONObject()
                404 -> null
                else -> throw java.io.IOException(error(c))
            }
        } finally { c.disconnect() }
    }

    override fun write(key: String, data: JSONObject, summary: String) {
        val c = open("/api/records/$key", 5000, "PUT")
        c.doOutput = true
        c.setRequestProperty("Content-Type", "application/json")
        try {
            c.outputStream.use { it.write(JSONObject().put("data", data).put("summary", summary).toString().toByteArray()) }
            if (c.responseCode !in 200..299) throw java.io.IOException(error(c))
        } finally { c.disconnect() }
    }

    override fun reachable() = runCatching { ping() }.isSuccess

    /** The server's version and features, checking the token too. Throws with a readable message. */
    fun ping(): Pair<String, Set<String>> {
        val c = open("/api/ping", 4000)
        val version = try {
            if (c.responseCode != 200) throw java.io.IOException(error(c))
            val j = JSONObject(c.inputStream.bufferedReader().readText())
            if (j.optString("name") != "brookstream") throw java.io.IOException("That address isn't a Brookstream server.")
            val f = j.optJSONArray("features")
            j.optString("version") to (0 until (f?.length() ?: 0)).map { f!!.getString(it) }.toSet()
        } finally { c.disconnect() }
        // A record nobody writes: 404 means the token was accepted.
        val r = open("/api/records/check", 4000)
        try {
            if (r.responseCode == 401) throw java.io.IOException("The server refused the token.")
        } finally { r.disconnect() }
        return version
    }

    private fun error(c: HttpURLConnection) = runCatching { JSONObject(c.errorStream.bufferedReader().readText()).optString("error") }
        .getOrNull().orEmpty().ifEmpty { "HTTP ${c.responseCode}" }

    companion object {
        /** The server set in Settings, or null. Cached while the address, token and features stay the same. */
        fun fromSettings(): BrookstreamServer? {
            val url = Settings.serverUrl.trim()
            if (!url.startsWith("http://") && !url.startsWith("https://")) return null
            val key = listOf(url, Settings.serverToken, Settings.serverFeatures)
            cached?.takeIf { it.first == key }?.let { return it.second }
            val features = Settings.serverFeatures.split(',').filter { it.isNotEmpty() }.toSet()
            return BrookstreamServer(url, Settings.serverToken, features).also { cached = key to it }
        }
        @Volatile private var cached: Pair<List<String>, BrookstreamServer>? = null

        /** Asks the server set in Settings what it does now (it may have gained a model or media folders). */
        fun recheck() {
            val s = fromSettings() ?: return
            runCatching { s.ping() }.onSuccess { (_, f) -> Settings.serverFeatures = f.sorted().joinToString(",") }
        }
    }
}

/** A small secret (the server token) kept encrypted with a key in the Android Keystore. */
object Secrets {
    private const val ALIAS = "brookstream-secrets"

    private fun key(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        val gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        gen.init(KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
        return gen.generateKey()
    }

    fun seal(plain: String): String {
        if (plain.isEmpty()) return ""
        val c = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, key()) }
        return Base64.encodeToString(c.iv + c.doFinal(plain.toByteArray()), Base64.NO_WRAP)
    }

    fun open(sealed: String): String = runCatching {
        if (sealed.isEmpty()) return ""
        val b = Base64.decode(sealed, Base64.NO_WRAP)
        val c = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, b, 0, 12)) }
        String(c.doFinal(b, 12, b.size - 12))
    }.getOrDefault("")
}
