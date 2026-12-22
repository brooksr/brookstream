package app.brookstream

import android.content.Context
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

    private val _library = kotlinx.coroutines.flow.MutableStateFlow<JSONObject?>(null)
    /** The latest library, for the Studio screens. */
    val libraryFlow: kotlinx.coroutines.flow.StateFlow<JSONObject?> = _library
    val library get() = _library.value
    private val wake = kotlinx.coroutines.channels.Channel<Unit>(kotlinx.coroutines.channels.Channel.CONFLATED)

    /** Sync again now (after a save), rather than at the next interval. */
    fun refreshSoon() { wake.trySend(Unit) }

    /** While the app is open: sync every few seconds while something is being made, else every five minutes. */
    suspend fun run(repo: Repo) {
        while (true) {
            val busy = sync(repo)
            // Unreachable (away from home, or the network not up yet): try again soon.
            withTimeoutOrNull(when (busy) { null -> 20000L; true -> 6000L; false -> 300000L }) { wake.receive() }
        }
    }

    /**
     * Puts Studio's shows into [repo] as ordinary shows (category "My Podcast"): finished episodes with their
     * chapters, and the script as an untimed transcript. True while something is being written or recorded, null when unreachable.
     */
    suspend fun sync(repo: Repo): Boolean? {
        val lib = runCatching { request("library") }
            .onFailure { android.util.Log.w("Studio", "library: " + it.javaClass.simpleName) }.getOrNull() ?: return null
        _library.value = lib
        val shows = mutableListOf<Show>()
        val eps = mutableMapOf<String, List<Episode>>()
        val extras = mutableMapOf<String, Extras>()
        var busy = false
        val list = lib.getJSONArray("shows")
        for (i in 0 until list.length()) {
            val s = list.getJSONObject(i)
            val id = Repo.STUDIO + s.getString("id")
            busy = busy || s.optBoolean("busy")
            val cover = s.optString("cover").takeIf { it.isNotEmpty() }?.let { runCatching { asset(it) }.getOrNull() }
            val episodes = mutableListOf<Episode>()
            val arr = s.getJSONArray("episodes")
            for (j in 0 until arr.length()) {
                val e = arr.getJSONObject(j)
                busy = busy || e.optBoolean("busy")
                if (!e.has("audio")) continue
                val eid = Repo.STUDIO + e.getString("id")
                // A news brief's sources go under its description, as links.
                val sources = e.optJSONArray("sources")?.let { a -> List(a.length()) { a.getJSONObject(it) } }.orEmpty()
                    .filter { it.optString("url").startsWith("https://") }
                    .joinToString("\n") { it.optString("outlet") + ": " + it.optString("title") + "\n" + it.optString("url") }
                episodes += Episode(eid, id, e.optString("title"), e.optLong("created"), e.optInt("seconds"),
                    AUDIO + e.getString("audio"), listOf(e.optString("description"), sources.takeIf { it.isNotEmpty() }?.let { "Sources\n$it" })
                        .filterNot { it.isNullOrBlank() }.joinToString("\n\n"))
                val chapters = e.optJSONArray("chapters")?.let { c -> List(c.length()) { c.getJSONObject(it) } }.orEmpty()
                    .map { Chapter(it.optInt("start"), it.optString("title")) }
                extras[eid] = Extras(chapters.takeIf { it.size > 1 }.orEmpty(), scriptLines(e.optString("script")), timed = false)
            }
            episodes.sortByDescending { it.date }
            shows += Show(id, s.getString("title"), s.optString("profile"), "", cover?.let { android.net.Uri.fromFile(it).toString() } ?: "",
                episodes.firstOrNull()?.date ?: 0L, category = "My Podcast")
            eps[id] = episodes
        }
        repo.applyStudio(shows, eps, extras)
        return busy
    }

    /** The script's spoken lines (chapter headings and [reading notes] left out); A: and B: become the speakers. */
    private fun scriptLines(script: String) = script.lines().map { it.replace(NOTE, " ").replace(Regex(" {2,}"), " ").trim() }.filter { it.isNotEmpty() && !it.startsWith("#") }.map { line ->
        val m = Regex("^(?:Speaker |Host )?([AB12]):\\s*", RegexOption.IGNORE_CASE).find(line)
        Line(0, m?.groupValues?.get(1)?.uppercase()?.let { if (it == "B" || it == "2") "B" else "A" }.orEmpty(), m?.let { line.substring(it.range.last + 1) } ?: line)
    }

    /** The JSON of one show, or one of its episodes, for the edit forms. */
    fun item(showId: String, episodeId: String? = null): JSONObject? {
        val shows = library?.optJSONArray("shows") ?: return null
        val show = (0 until shows.length()).map { shows.getJSONObject(it) }.firstOrNull { it.getString("id") == showId } ?: return null
        if (episodeId == null) return show
        val eps = show.getJSONArray("episodes")
        return (0 until eps.length()).map { eps.getJSONObject(it) }.firstOrNull { it.getString("id") == episodeId }
    }

    companion object {
        private val NOTE = Regex("\\[[^\\[\\]]{1,200}]")
        /** An episode's audio, which [dataSource] fetches over the authenticated connection. */
        const val AUDIO = "studio-audio:"
        fun studioId(id: String) = id.removePrefix(Repo.STUDIO)

        /** Wraps the player's data sources so Studio audio plays (from the private cache) like any other URL. */
        fun dataSource(context: Context, upstream: androidx.media3.datasource.DataSource.Factory) =
            androidx.media3.datasource.ResolvingDataSource.Factory(upstream) { spec ->
                val uri = spec.uri.toString()
                if (!uri.startsWith(AUDIO)) spec else {
                    val client = get(context) ?: throw IOException("Studio isn't paired on this phone.")
                    val file = runBlocking { client.asset(uri.removePrefix(AUDIO)) }
                    spec.withUri(android.net.Uri.fromFile(file))
                }
            }

        private var instance: StudioClient? = null
        @Synchronized fun get(context: Context): StudioClient? {
            val app = context.applicationContext
            return instance ?: Addons.current.studio(app)?.let { StudioClient(app, it).also { client -> instance = client } }
        }
    }
}
