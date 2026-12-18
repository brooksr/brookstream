package app.brookstream

import android.content.Context
import android.util.Xml
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import org.xmlpull.v1.XmlPullParser
import java.io.File
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.Locale

data class NewsFeed(val category: String, val name: String, val url: String)

data class Article(val id: String, val source: String, val category: String, val title: String, val link: String,
                   /** Unix seconds. */ val date: Long, val summary: String, val image: String,
                   /** The paper behind a Google News item; shown instead of the feed's name. */ val publisher: String = "")

/**
 * The News tab: articles from the feeds in tools/podcasts/news.json (bundled
 * in the app), read straight from each site so it works anywhere. Cached in
 * the app's files; refreshed on open when older than 30 minutes, or by pulling
 * down. Keeps the last 4 days, plus each feed's 3 newest from the last month. Articles open in the browser; read ones are dimmed.
 */
class News(private val context: Context) {
    private val dir = File(context.filesDir, "news").apply { mkdirs() }
    private val bundledJson = runCatching { JSONObject(context.assets.open("news.json").bufferedReader().readText()) }.getOrNull()
    /** The feeds in news.json (bundled). */
    private val bundled: List<NewsFeed> = runCatching {
        val a = bundledJson!!.getJSONArray("feeds")
        (0 until a.length()).map { a.getJSONObject(it) }.map { NewsFeed(it.getString("category"), it.getString("name"), it.getString("url")) }
    }.getOrDefault(emptyList())
    /** The order categories show in: news.json's "categories" when it has one, else as its feeds first use them. */
    val categoryOrder: List<String> = bundledJson?.optJSONArray("categories")?.let { a -> (0 until a.length()).map { a.getString(it) } }
        ?: bundled.map { it.category }.distinct()

    /** Feeds added on this phone with Find (news/user-feeds.json). */
    private val _userFeeds = MutableStateFlow(runCatching {
        val a = JSONArray(File(dir, "user-feeds.json").readText())
        (0 until a.length()).map { a.getJSONObject(it) }.map { NewsFeed(it.getString("category"), it.getString("name"), it.getString("url")) }
    }.getOrDefault(emptyList()))
    val userFeeds: StateFlow<List<NewsFeed>> = _userFeeds.asStateFlow()

    val feeds: List<NewsFeed> get() = bundled + _userFeeds.value.filter { u -> bundled.none { it.url == u.url } }
    fun has(url: String) = feeds.any { it.url == url }

    private fun saveUserFeeds() = File(dir, "user-feeds.json").writeText(JSONArray(_userFeeds.value.map {
        JSONObject().put("category", it.category).put("name", it.name).put("url", it.url) }).toString())

    /** Adds a feed (Find) and fetches it at once. */
    suspend fun addFeed(f: NewsFeed) = withContext(Dispatchers.IO) {
        if (has(f.url)) return@withContext
        _userFeeds.value = _userFeeds.value + f
        saveUserFeeds()
        runCatching { fetch(f) }.getOrNull()?.let { got -> _articles.value = (got + _articles.value).distinctBy { it.id + it.source }.sortedByDescending { it.date } }
    }

    fun removeFeed(url: String) {
        val gone = _userFeeds.value.firstOrNull { it.url == url } ?: return
        _userFeeds.value = _userFeeds.value - gone
        saveUserFeeds()
        _articles.value = _articles.value.filter { it.source != gone.name }
    }

    /** A feed's newest few headlines, to look at before adding it. Null if it can't be read as RSS or Atom. */
    suspend fun preview(url: String, name: String): List<Article>? = withContext(Dispatchers.IO) {
        runCatching { fetch(NewsFeed("Preview", name, url)) }.getOrNull()?.takeIf { it.isNotEmpty() }?.sortedByDescending { it.date }?.take(5)
    }

    // ---------- finding feeds ----------

    /** A feed found by [searchFeeds] or [discover]: [followers] and [perWeek] from Feedly (0 when unknown); [updated] Unix seconds. */
    data class FeedHit(val title: String, val url: String, val website: String, val description: String, val followers: Int,
                       val perWeek: Float, val updated: Long, val language: String, val icon: String, val topics: List<String>)

    private fun httpGet(url: String, timeout: Int = 12000): String? = runCatching {
        val c = URL(url).openConnection() as HttpURLConnection
        c.connectTimeout = 6000; c.readTimeout = timeout; c.instanceFollowRedirects = true
        c.setRequestProperty("User-Agent", "Mozilla/5.0 (Android) Brookstream/1.0")
        try { if (c.responseCode == 200) c.inputStream.bufferedReader().readText() else null } finally { c.disconnect() }
    }.getOrNull()

    /** Feedly's directory: publishers and topics matching [query] ([locale] e.g. "en", or "" for any). */
    suspend fun searchFeeds(query: String, locale: String): List<FeedHit>? = withContext(Dispatchers.IO) {
        val raw = httpGet("https://cloud.feedly.com/v3/search/feeds?count=60&query=" + java.net.URLEncoder.encode(query.trim(), "UTF-8") +
            (if (locale.isNotEmpty()) "&locale=$locale" else "")) ?: return@withContext null
        runCatching {
            val a = JSONObject(raw).getJSONArray("results")
            (0 until a.length()).map { a.getJSONObject(it) }.filter { it.optString("feedId").startsWith("feed/") }.map { r ->
                FeedHit(r.optString("title").trim(), r.getString("feedId").removePrefix("feed/"), r.optString("website"), r.optString("description").trim(),
                    r.optInt("subscribers"), r.optDouble("velocity", 0.0).toFloat(), r.optLong("lastUpdated") / 1000, r.optString("language"),
                    r.optString("iconUrl").ifEmpty { r.optString("visualUrl") },
                    r.optJSONArray("topics")?.let { t -> (0 until t.length()).map { t.getString(it) } }.orEmpty())
            }
        }.getOrNull()
    }

    /** A Google News feed for any topic or phrase (optionally only from one site, e.g. "site:latimes.com"). */
    fun googleNews(query: String) = FeedHit("Google News: ${query.trim()}",
        "https://news.google.com/rss/search?q=" + java.net.URLEncoder.encode(query.trim(), "UTF-8") + "&hl=en-US&gl=US&ceid=US:en",
        "https://news.google.com", "Every outlet Google News finds for “${query.trim()}”.", 0, 0f, 0, "en", "", emptyList())

    /** The feeds a website advertises (its <link rel="alternate"> tags), else the usual /feed and /rss addresses that answer. */
    suspend fun discover(site: String): List<FeedHit> = withContext(Dispatchers.IO) {
        val base = site.trim().let { if (it.startsWith("http")) it else "https://$it" }.trimEnd('/')
        val html = httpGet(base).orEmpty()
        val found = Regex("""<link\b[^>]*>""", RegexOption.IGNORE_CASE).findAll(html).map { it.value }
            .filter { Regex("""type=["']application/(rss|atom)\+xml""", RegexOption.IGNORE_CASE).containsMatchIn(it) }
            .mapNotNull { tag ->
                val href = Regex("""href=["']([^"']+)""", RegexOption.IGNORE_CASE).find(tag)?.groupValues?.get(1) ?: return@mapNotNull null
                val title = Regex("""title=["']([^"']+)""", RegexOption.IGNORE_CASE).find(tag)?.groupValues?.get(1).orEmpty()
                runCatching { URL(URL(base + "/"), href.replace("&amp;", "&")).toString() }.getOrNull()?.let { it to title }
            }.distinctBy { it.first }.toList()
        val candidates = found.ifEmpty { listOf("/feed", "/rss", "/feed.xml", "/rss.xml", "/atom.xml", "/index.xml").map { (base + it) to "" } }
        val host = runCatching { URL(base).host.removePrefix("www.") }.getOrDefault(base)
        candidates.take(8).mapNotNull { (u, title) ->
            val items = runCatching { fetch(NewsFeed("Preview", host, u)) }.getOrNull() ?: return@mapNotNull null
            if (items.isEmpty()) return@mapNotNull null
            FeedHit(title.ifEmpty { host }.replace("&amp;", "&"), u, base, items.take(2).joinToString(" · ") { it.title }, 0, 0f,
                items.maxOf { it.date }, "", "", emptyList())
        }
    }

    private val _articles = MutableStateFlow<List<Article>>(emptyList())
    val articles: StateFlow<List<Article>> = _articles.asStateFlow()
    private val _refreshing = MutableStateFlow(false)
    val refreshing: StateFlow<Boolean> = _refreshing.asStateFlow()
    private val _read = MutableStateFlow<Set<String>>(emptySet())
    val read: StateFlow<Set<String>> = _read.asStateFlow()
    private var fetchedAt = 0L

    init {
        runCatching {
            val j = JSONObject(File(dir, "articles.json").readText())
            fetchedAt = j.optLong("at")
            val a = j.getJSONArray("articles")
            _articles.value = (0 until a.length()).map { a.getJSONObject(it) }.map {
                Article(it.getString("id"), it.getString("source"), it.getString("category"), it.getString("title"), it.getString("link"),
                    it.getLong("date"), it.optString("summary"), it.optString("image"), it.optString("publisher"))
            }.filterNot(::isAd)
        }
        runCatching {
            val a = JSONArray(File(dir, "read.json").readText())
            _read.value = (0 until a.length()).map { a.getString(it) }.toSet()
        }
    }

    fun markRead(a: Article) {
        _read.value = _read.value + a.id
        // Only articles still listed need remembering.
        val keep = _articles.value.map { it.id }.toSet()
        File(dir, "read.json").writeText(JSONArray(_read.value.filter { it in keep }).toString())
    }

    suspend fun refresh(force: Boolean) = withContext(Dispatchers.IO) {
        if (!force && System.currentTimeMillis() - fetchedAt < 30 * 60_000 && _articles.value.isNotEmpty()) return@withContext
        _refreshing.value = true
        try {
            val sem = Semaphore(8)
            val fresh = coroutineScope {
                feeds.map { f -> async { sem.withPermit { runCatching { fetch(f) }.getOrNull() } } }.awaitAll()
            }
            // A feed that failed keeps its articles from last time.
            val old = _articles.value.groupBy { it.source }
            val all = feeds.zip(fresh).flatMap { (f, got) -> got ?: old[f.name].orEmpty() }
            // The last 4 days, plus each feed's 3 newest from the last month (for sites that post rarely).
            val now = System.currentTimeMillis() / 1000
            val recent = all.filter { it.date == 0L || it.date > now - 4 * 86400 }
            val slow = all.groupBy { it.source }.values.flatMap { list -> list.sortedByDescending { it.date }.take(3).filter { it.date > now - 30 * 86400 } }
            // The same story can come from a paper's feed and a Google News search.
            _articles.value = (recent + slow).distinctBy { it.link }.distinctBy { it.title.lowercase() }.sortedByDescending { it.date }
            fetchedAt = System.currentTimeMillis()
            val a = JSONArray()
            _articles.value.forEach {
                a.put(JSONObject().put("id", it.id).put("source", it.source).put("category", it.category).put("title", it.title)
                    .put("link", it.link).put("date", it.date).put("summary", it.summary).put("image", it.image).put("publisher", it.publisher))
            }
            File(dir, "articles.json").writeText(JSONObject().put("at", fetchedAt).put("articles", a).toString())
        } finally {
            _refreshing.value = false
        }
    }

    private fun fetch(f: NewsFeed): List<Article> {
        var u = URL(f.url)
        repeat(5) {
            val c = u.openConnection() as HttpURLConnection
            c.connectTimeout = 10000
            c.readTimeout = 20000
            c.instanceFollowRedirects = false
            c.setRequestProperty("User-Agent", Repo.USER_AGENT)
            val code = c.responseCode
            if (code in 300..399) {
                val loc = c.getHeaderField("Location"); c.disconnect()
                u = URL(u, loc ?: return emptyList())
                return@repeat
            }
            try {
                return if (code == 200) c.inputStream.buffered().use { parse(f, it) }.filterNot(::isAd).take(25) else emptyList()
            } finally { c.disconnect() }
        }
        return emptyList()
    }

    companion object {
        // Advertising that papers syndicate into their feeds (the VC Star's Google News feed carries
        // USA Today's shopping and betting posts): offers, deals, odds pages, ticket pushes, press releases.
        private val AD = Regex("(?i)(\\b\\d+% off\\b|\\bsave (up to )?(\\$|\\d)|\\bstarts? at (just )?\\$|\\bjust \\$\\d|\\bon sale\\b|\\bdeals?\\b|" +
            "\\bcoupons?\\b|\\bpromo codes?\\b|\\bget tickets\\b|\\btickets (now|on sale)\\b|five-star reviews|\\bwe tested\\b|\\bbuy(ing)? guide\\b|" +
            "\\bgift (ideas|guide)\\b|\\bodds,? picks\\b|\\bbetting odds\\b|\\bprop bets\\b|\\bpicks and predictions\\b|\\bsportsbook\\b|" +
            "\\bpress release\\b|\\bsponsored\\b|\\bpaid content\\b|\\$\\d[\\d,]*(\\.\\d\\d)? (pair|set|deal)|\\bauto[- ]deliver)")
        private val PRESS = Regex("\\b(Strengthens|Launches|Unveils|Announces|Introduces|Expands|Partners|Debuts)\\b")

        /** An advertisement, not news; or nothing at all (an empty headline). */
        fun isAd(a: Article): Boolean {
            val t = a.title.trim()
            if (t.isEmpty() || AD.containsMatchIn(t)) return true
            // "ComplyCube Strengthens Digital Trust with Qualified eSignatures": a press release's Title Case.
            val words = t.split(Regex("\\s+")).filter { it.first().isLetter() }
            return words.size >= 5 && words.count { it.first().isUpperCase() } >= words.size * 0.8 && PRESS.containsMatchIn(t)
        }

        private val formats = listOf("EEE, dd MMM yyyy HH:mm:ss Z", "EEE, dd MMM yyyy HH:mm:ss zzz", "EEE, dd MMM yyyy HH:mm Z",
            "yyyy-MM-dd'T'HH:mm:ssXXX", "yyyy-MM-dd'T'HH:mm:ss.SSSXXX", "yyyy-MM-dd'T'HH:mm:ss'Z'", "yyyy-MM-dd")

        fun date(s: String): Long {
            val v = s.trim().replace(Regex("\\s+"), " ")
            for (f in formats) runCatching { return SimpleDateFormat(f, Locale.US).apply { timeZone = java.util.TimeZone.getTimeZone("UTC") }.parse(v)!!.time / 1000 }
            return 0
        }

        private fun firstImage(html: String) = Regex("<img[^>]+src=[\"']([^\"']+)[\"']", RegexOption.IGNORE_CASE).find(html)?.groupValues?.get(1).orEmpty()

        /** RSS 2.0, RSS 1.0 (RDF) and Atom. */
        fun parse(f: NewsFeed, input: InputStream): List<Article> {
            val p = Xml.newPullParser()
            p.setFeature(XmlPullParser.FEATURE_PROCESS_NAMESPACES, true)
            p.setInput(input, null)
            val out = mutableListOf<Article>()
            var inItem = false
            var title = ""; var link = ""; var date = ""; var summary = ""; var content = ""; var image = ""; var guid = ""; var publisher = ""
            while (p.next() != XmlPullParser.END_DOCUMENT) {
                val name = p.name
                if (p.eventType == XmlPullParser.START_TAG) {
                    if (name == "item" || name == "entry") {
                        inItem = true; title = ""; link = ""; date = ""; summary = ""; content = ""; image = ""; guid = ""; publisher = ""
                        continue
                    }
                    if (!inItem) continue
                    val media = p.namespace.contains("search.yahoo.com/mrss")
                    when {
                        media && (name == "content" || name == "thumbnail") -> {
                            val type = p.getAttributeValue(null, "type").orEmpty() + p.getAttributeValue(null, "medium").orEmpty()
                            if (image.isEmpty() && (type.isEmpty() || "image" in type)) image = p.getAttributeValue(null, "url").orEmpty()
                        }
                        else -> when (name) {
                        "title" -> title = p.nextText()
                        "link" -> {
                            val href = p.getAttributeValue(null, "href")
                            val rel = p.getAttributeValue(null, "rel")
                            if (href != null) { if (rel == null || rel == "alternate") link = href } else link = p.nextText().trim()
                        }
                        "guid", "id" -> guid = p.nextText().trim()
                        "source" -> publisher = p.nextText().trim()
                        "pubDate", "published", "updated", "date" -> { val d = p.nextText(); if (date.isEmpty() || name == "published") date = d }
                        "description", "summary" -> summary = p.nextText()
                        "encoded", "content" -> content = runCatching { p.nextText() }.getOrDefault("")
                        "enclosure" -> if (image.isEmpty() && p.getAttributeValue(null, "type").orEmpty().startsWith("image")) image = p.getAttributeValue(null, "url").orEmpty()
                        }
                    }
                } else if (p.eventType == XmlPullParser.END_TAG && (name == "item" || name == "entry")) {
                    inItem = false
                    if (title.isBlank() || link.isBlank()) continue
                    if (image.isEmpty()) image = firstImage(content.ifEmpty { summary })
                    var headline = Repo.plain(title)
                    // Google News: "Headline - Paper", and a summary that only repeats the headline.
                    var text = Repo.plain(summary.ifEmpty { content }, 280)
                    if (publisher.isNotEmpty()) {
                        headline = headline.removeSuffix(" - $publisher")
                        if (Regex("\\bobituar(y|ies)\\b", RegexOption.IGNORE_CASE).containsMatchIn(headline)) continue
                        if (text.startsWith(headline.take(40))) text = ""
                    }
                    out += Article(Repo.episodeId(guid.ifEmpty { link }), f.name, f.category, headline, link, date(date), text, image, publisher)
                }
            }
            return out
        }
    }
}
