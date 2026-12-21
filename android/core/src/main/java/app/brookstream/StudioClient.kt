package app.brookstream

import android.content.Context
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import java.io.File
import java.io.IOException
import java.net.URL
import java.security.KeyStore
import java.security.cert.CertificateFactory
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory
import kotlinx.coroutines.*
import org.json.JSONObject

data class StudioConnection(val endpoints: List<String>, val token: String, val certificate: String, val bookClub: Boolean = false)

class StudioClient private constructor(context: Context, private val config: StudioConnection) {
    private val cache = File(context.cacheDir, "studio")
    private val tls by lazy {
        val cert = CertificateFactory.getInstance("X.509").generateCertificate(config.certificate.byteInputStream())
        val store = KeyStore.getInstance(KeyStore.getDefaultType()).apply {
            load(null, null)
            setCertificateEntry("studio", cert)
        }
        val trust = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply { init(store) }
        SSLContext.getInstance("TLS").apply { init(null, trust.trustManagers, null) }.socketFactory
    }
    @Volatile private var preferred = config.endpoints.first()

    internal val bookClub = if (config.bookClub) BookClub(context, this) else null

    // Fail over only before sending a request. Never replay a submitted generation job.
    private fun open(path: String, post: Boolean): HttpsURLConnection {
        for (base in (listOf(preferred) + config.endpoints).distinct()) {
            val c = URL("$base/$path").openConnection() as HttpsURLConnection
            c.sslSocketFactory = tls
            c.instanceFollowRedirects = false
            c.connectTimeout = 3000
            c.readTimeout = if (post) 240000 else 45000
            c.useCaches = false
            c.setRequestProperty("Authorization", "Bearer " + config.token)
            if (post) {
                c.doOutput = true
                c.requestMethod = "POST"
                c.setRequestProperty("Content-Type", "application/json")
            }
            try {
                c.connect()
                preferred = base
                return c
            } catch (_: IOException) { c.disconnect() }
        }
        throw IOException("Connect to your private network to reach Studio.")
    }

    suspend fun request(path: String, body: JSONObject? = null): JSONObject = withContext(Dispatchers.IO) {
        val c = open(path, body != null)
        try {
            if (body != null) c.outputStream.use { it.write(body.toString().toByteArray()) }
            if (c.responseCode != 200) throw IOException("Studio request failed (${c.responseCode}). Check the form and connection.")
            JSONObject(c.inputStream.bufferedReader().use { it.readText() })
        } finally { c.disconnect() }
    }

    suspend fun asset(name: String): File = withContext(Dispatchers.IO) {
        require(Regex("[a-f0-9]{32}\\.(jpg|mp3)").matches(name))
        cache.mkdirs()
        val file = File(cache, name)
        if (file.isFile) return@withContext file
        val temp = File.createTempFile("load", ".tmp", cache)
        val c = open(name, false)
        try {
            c.inputStream.use { input -> temp.outputStream().use { input.copyTo(it) } }
            check(temp.length() > 0 && temp.length() == c.contentLengthLong && temp.renameTo(file))
            file
        } finally { c.disconnect(); temp.delete() }
    }

    suspend fun media(show: JSONObject, ep: JSONObject): MediaItem {
        val file = asset(ep.getString("audio"))
        return MediaItem.Builder().setMediaId(PrivateStream.PREFIX + ep.getString("id"))
            .setUri(android.net.Uri.fromFile(file))
            .setMediaMetadata(MediaMetadata.Builder().setTitle(ep.getString("title"))
                .setArtist(show.getString("title")).setAlbumTitle(show.getString("title")).build()).build()
    }

    /** Studio's shows as Shows-page cards (category "My Podcast"), covers from the private cache. Empty when unreachable. */
    suspend fun shows(): List<Show> = runCatching {
        val shows = request("library").getJSONArray("shows")
        List(shows.length()) { i ->
            val s = shows.getJSONObject(i)
            val eps = s.getJSONArray("episodes")
            val newest = (0 until eps.length()).map { eps.getJSONObject(it) }.filter { it.has("audio") }
                .maxOfOrNull { it.getLong("created") } ?: 0L
            val cover = s.optString("cover").takeIf { it.isNotEmpty() }?.let { runCatching { asset(it) }.getOrNull() }
            Show(PREFIX + s.getString("id"), s.getString("title"), "Studio", "", cover?.let { android.net.Uri.fromFile(it).toString() } ?: "",
                newest, category = "My Podcast")
        }
    }.getOrDefault(emptyList())

    companion object {
        private const val PREFIX = "studio:"
        fun isStudio(id: String) = id.startsWith(PREFIX)
        fun studioId(id: String) = id.removePrefix(PREFIX)

        private var instance: StudioClient? = null
        @Synchronized fun get(context: Context): StudioClient? {
            val app = context.applicationContext
            return instance ?: Addons.current.studio(app)?.let { StudioClient(app, it).also { client -> instance = client } }
        }
    }
}
