package app.brookstream

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.BookmarkBorder
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.SmartDisplay
import androidx.compose.material.icons.filled.Star
import androidx.compose.material3.*
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.edit
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import coil3.compose.AsyncImage
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

/** A movie or show on one or more of our streaming services (tools/watch/build.py). */
data class Title(
    val id: String, val movie: Boolean, val title: String, val year: Int, val genres: List<String>, val rated: String,
    val overview: String, val poster: String, val backdrop: String, val imdb: String,
    /** 0 when IMDb has no rating. */
    val imdbRating: Float, val imdbVotes: Int, val popularity: Float,
    val cast: List<String>,
    /** Director(s) of a movie, creator(s) of a show. */
    val by: List<String>,
    /** YouTube video ID. */
    val trailer: String,
    /** Service keys, e.g. netflix, prime. Empty: on none of ours (see [elsewhere]). */
    val services: List<String>,
    /** Minutes (movies). */
    val runtime: Int,
    val seasons: Int, val ended: Boolean, val lastYear: Int,
    /** When it's on none of our services: where else it streams ("HBO Max"), and "Rent or buy". */
    val elsewhere: List<String> = emptyList(),
    /** From Wikidata (build.py): "Oscar: Best Picture" for a win, "Oscar nominee: Best Actor" for a nomination. */
    val awards: List<String> = emptyList(),
    /** A full image URL, for titles from your media server that aren't in the Watch list. */
    val art: String = "",
    /** Only on your media server (Local Media): not in the Watch list, so no services, sources or My list. */
    val localOnly: Boolean = false,
) {
    val onOurs get() = services.isNotEmpty()
    val tmdbId get() = id.drop(1)
    /** "2008–2013", "2019–" or "1972". */
    val years get() = when {
        movie || year == 0 -> if (year > 0) "$year" else ""
        ended && lastYear > year -> "$year–$lastYear"
        ended -> "$year"
        else -> "$year–"
    }
    /** Out (a movie) or on the air (a show) at some point from [from] to [to], inclusive. */
    fun aired(from: Int, to: Int): Boolean {
        if (year == 0) return false
        val end = if (movie) year else if (ended) maxOf(year, lastYear) else java.util.Calendar.getInstance().get(java.util.Calendar.YEAR)
        return year <= to && end >= from
    }
    val wins get() = awards.count { !it.contains(" nominee:") }
    val length get() = if (movie) (if (runtime > 0) mins(runtime * 60) else "") else if (seasons > 0) "$seasons season" + (if (seasons > 1) "s" else "") else ""
}

class Service(val key: String, val label: String)

/** A movie or show in your media server. [url]: the file (movies). */
data class LocalItem(val id: String, val movie: Boolean, val name: String, val year: Int, val imdb: String, val overview: String,
                     val art: String, val added: Long, val secs: Int, val url: String)
data class LocalEpisode(val id: String, val season: Int, val episode: Int, val name: String, val secs: Int, val url: String)

/**
 * The Watch tab's list: the home server publishes the newest (watch/watch.json, weekly);
 * until it's been reached, the copy bundled in the app. Saved titles ("My list") are kept on the phone
 * and handed to the build's add-ons (Addons.savedChanged), which may show them elsewhere.
 */
class Watch(private val context: Context) {
    private val file = File(context.filesDir, "watch.json")
    private val url get() = Addons.current.server?.file("watch/watch.json")
    private val prefs = context.getSharedPreferences("watch", 0)

    private val _titles = MutableStateFlow<List<Title>>(emptyList())
    val titles: StateFlow<List<Title>> = _titles.asStateFlow()
    private val _refreshing = MutableStateFlow(false)
    val refreshing: StateFlow<Boolean> = _refreshing.asStateFlow()
    private val _saved = MutableStateFlow(prefs.getStringSet("saved", emptySet()).orEmpty().toSet())
    val saved: StateFlow<Set<String>> = _saved.asStateFlow()
    var services: List<Service> = emptyList(); private set
    var images = "https://image.tmdb.org/t/p/"; private set
    /** The list's credit line, when it brings one (TMDB's terms ask for it). */
    var attribution = ""; private set
    /** Unix seconds the list was built. */
    var updated = 0L; private set
    private var loaded = false
    private var checkedAt = 0L

    private val _seen = MutableStateFlow(prefs.getStringSet("seen", emptySet()).orEmpty().toSet())
    /** Titles we've watched (the Seen button); kept on the phone. */
    val seen: StateFlow<Set<String>> = _seen.asStateFlow()
    fun toggleSeen(t: Title) {
        _seen.value = if (t.id in _seen.value) _seen.value - t.id else _seen.value + t.id
        prefs.edit { putStringSet("seen", _seen.value) }
    }

    /** Newest first. */
    private var order: List<String> = prefs.getString("savedOrder", null)?.split(',')?.filter { it.isNotEmpty() }.orEmpty()
    private val io = kotlinx.coroutines.CoroutineScope(kotlinx.coroutines.SupervisorJob() + Dispatchers.IO)
    /** Each start sends My list on, before the Watch tab is even opened. */
    init { pushSaved() }

    fun toggleSaved(t: Title) {
        _saved.value = if (t.id in _saved.value) _saved.value - t.id else _saved.value + t.id
        order = (order.filter { it != t.id } + if (t.id in _saved.value) listOf(t.id) else emptyList()).filter { it in _saved.value }
        prefs.edit { putStringSet("saved", _saved.value); putString("savedOrder", order.joinToString(",")) }
        pushSaved()
    }

    /** Tells the build's add-ons (which may copy My list somewhere, like a TV). */
    fun pushSaved() {
        Addons.current.savedChanged(context, order.filter { it in _saved.value } + _saved.value.filter { it !in order })
    }

    fun find(id: String) = _titles.value.firstOrNull { it.id == id } ?: _extra.value[id] ?: localTitles().firstOrNull { it.id == id }
    fun service(key: String) = services.firstOrNull { it.key == key }
    fun poster(t: Title, size: String = "w185") = if (t.art.isNotEmpty()) MediaServer.localize(t.art) else if (t.poster.isEmpty()) null else images + size + t.poster

    // ---------- your media server's movies and shows ----------

    private val _local = MutableStateFlow<List<LocalItem>?>(null)
    /** Your media server's movies and shows, newest first; null until first read. */
    val local: StateFlow<List<LocalItem>?> = _local.asStateFlow()
    var localError: String? = null; private set
    /** Free bytes on your media server, as of the last library read. */
    var laptopFree: Long? = null; private set

    suspend fun refreshLocal() {
        if (!MediaServer.configured) { localError = "No media server is set up."; _local.value = emptyList(); return }
        try {
            val j = JSONObject(MediaServer.request("/video/library", timeout = 20000))
            j.optJSONObject("space")?.optLong("free")?.takeIf { it > 0 }?.let { laptopFree = it }
            val a = j.getJSONArray("items")
            localError = null
            _local.value = (0 until a.length()).map { a.getJSONObject(it) }.map {
                LocalItem(it.getString("id"), it.optString("type") == "movie", it.optString("name"), it.optInt("year"), it.optString("imdb"),
                    it.optString("overview"), it.optString("art"), it.optLong("added"), it.optInt("secs"), it.optString("url"))
            }
        } catch (e: Exception) {
            localError = e.message
            if (_local.value == null) _local.value = emptyList()
        }
    }

    suspend fun episodes(item: LocalItem): Result<List<LocalEpisode>> = runCatching {
        val a = JSONObject(MediaServer.request("/video/library/${item.id}", timeout = 20000)).getJSONArray("episodes")
        (0 until a.length()).map { a.getJSONObject(it) }.map {
            LocalEpisode(it.getString("id"), it.optInt("season"), it.optInt("episode"), it.optString("name"), it.optInt("secs"), it.optString("url"))
        }.sortedWith(compareBy({ it.season }, { it.episode }))
    }

    /** Your media server's copy of [t], matched by IMDb id (or the server's id of a local-only title). */
    fun localFor(t: Title): LocalItem? {
        val l = _local.value ?: return null
        return if (t.localOnly) l.firstOrNull { "j" + it.id == t.id } else if (t.imdb.isEmpty()) null else l.firstOrNull { it.imdb == t.imdb }
    }

    /** Local Media as titles: the Watch list's own entry when there is one, else one made from the server's. */
    fun localTitles(): List<Title> {
        val l = _local.value ?: return emptyList()
        val byImdb = _titles.value.filter { it.imdb.isNotEmpty() }.associateBy { it.imdb }
        return l.map { i ->
            byImdb[i.imdb] ?: Title("j" + i.id, i.movie, i.name, i.year, emptyList(), "", i.overview, "", "", i.imdb, 0f, 0, 0f,
                emptyList(), emptyList(), "", emptyList(), i.secs / 60, 0, false, 0, art = i.art, localOnly = true)
        }
    }
    fun backdrop(t: Title) = if (t.backdrop.isEmpty()) null else images + "w780" + t.backdrop

    /** The saved or bundled list, then the home server's if it's newer (checked at most every 6 hours unless [force]). */
    suspend fun refresh(force: Boolean) = withContext(Dispatchers.IO) {
        if (!loaded) {
            loaded = true
            _refreshing.value = true   // "Loading…" rather than "No list yet" while it's read
            val text = runCatching { file.readText() }.getOrNull() ?: runCatching { context.assets.open("watch.json").bufferedReader().readText() }.getOrNull()
            text?.let { runCatching { parse(it) } }
            _refreshing.value = false
        }
        val u = url ?: return@withContext
        if (!force && System.currentTimeMillis() - checkedAt < 6 * 3600_000L) return@withContext
        pushSaved()
        _refreshing.value = true
        try {
            val text = runCatching {
                val c = URL(u).openConnection() as HttpURLConnection
                c.connectTimeout = 5000
                c.readTimeout = 30000
                c.setRequestProperty("User-Agent", Repo.USER_AGENT)
                try { if (c.responseCode == 200) c.inputStream.bufferedReader().readText() else null } finally { c.disconnect() }
            }.getOrNull()
            if (text != null) {
                checkedAt = System.currentTimeMillis()
                val before = updated
                runCatching { parse(text) }
                if (updated > before) file.writeText(text)
            }
        } finally {
            _refreshing.value = false
        }
    }

    private fun parse(text: String) {
        val j = JSONObject(text)
        val at = j.optLong("updated")
        if (at <= updated) return
        fun strings(a: JSONArray?) = if (a == null) emptyList() else (0 until a.length()).map { a.getString(it) }
        val s = j.getJSONArray("services")
        services = (0 until s.length()).map { s.getJSONObject(it) }.map { Service(it.getString("key"), it.getString("label")) }
        images = j.optString("images", images)
        attribution = j.optString("attribution")
        val a = j.getJSONArray("titles")
        _titles.value = (0 until a.length()).map { titleOf(a.getJSONObject(it)) }
        updated = at
    }

    private fun titleOf(it: JSONObject): Title {
        fun strings(a: JSONArray?) = if (a == null) emptyList() else (0 until a.length()).map { a.getString(it) }
        return Title(it.getString("id"), it.optString("kind") == "movie", it.getString("title"), it.optInt("year"), strings(it.optJSONArray("genres")),
            it.optString("rated"), it.optString("overview"), it.optString("poster"), it.optString("backdrop"), it.optString("imdb"),
            it.optDouble("imdbRating", 0.0).toFloat(), it.optInt("imdbVotes"), it.optDouble("popularity", 0.0).toFloat(),
            strings(it.optJSONArray("cast")), strings(it.optJSONArray("by")), it.optString("trailer"), strings(it.optJSONArray("services")),
            it.optInt("runtime"), it.optInt("seasons"), it.optBoolean("ended"), it.optInt("lastYear"), strings(it.optJSONArray("elsewhere")),
            awards = strings(it.optJSONArray("awards")))
    }

    private val _extra = MutableStateFlow<Map<String, Title>>(emptyMap())
    /** Titles found by [searchTmdb] that the weekly list doesn't have (it keeps each service's most popular ~900). */
    val extra: StateFlow<Map<String, Title>> = _extra.asStateFlow()

    /** TMDB through your media server (its /watch/search): movies and shows not in the list, with our services worked out. */
    suspend fun searchTmdb(q: String): Result<List<Title>> = runCatching {
        val a = JSONObject(MediaServer.request("/watch/search?q=" + Uri.encode(q), timeout = 30000)).getJSONArray("titles")
        val have = _titles.value.mapTo(HashSet()) { it.id }
        (0 until a.length()).map { titleOf(a.getJSONObject(it)) }.filter { it.id !in have }
            .also { found -> _extra.value = _extra.value + found.associateBy { it.id } }
    }
}

// ---------- opening a title in its app ----------

/** Each service's Android app, and its search (which the app opens when it handles the link, else the browser). */
private val APPS = mapOf(
    "netflix" to "com.netflix.mediaclient",
    "prime" to "com.amazon.avod.thirdpartyclient",
    "disney" to "com.disney.disneyplus",
    "hulu" to "com.hulu.plus",
    "paramount" to "com.cbs.app",
    "tubi" to "com.tubitv",
    "youtube" to "com.google.android.youtube",
    "max" to "com.wbd.stream",
    "apple" to "com.apple.atve.androidtv.appletv",
    "peacock" to "com.peacocktv.peacockandroid",
    "pluto" to "tv.pluto.android",
)

private fun searchUrl(service: String, t: Title): String {
    val q = Uri.encode(t.title)
    return when (service) {
        "netflix" -> "https://www.netflix.com/search?q=$q"
        "prime" -> "https://www.amazon.com/gp/video/search?phrase=$q"
        "disney" -> "https://www.disneyplus.com/search?q=$q"
        "hulu" -> "https://www.hulu.com/search?q=$q"
        "paramount" -> "https://www.paramountplus.com/search/?q=$q"
        "tubi" -> "https://tubitv.com/search/$q"
        "max" -> "https://play.max.com/search?q=$q"
        "apple" -> "https://tv.apple.com/search?term=$q"
        "peacock" -> "https://www.peacocktv.com/search?q=$q"
        "pluto" -> "https://pluto.tv/search/details?query=$q"
        "youtube" -> "https://www.youtube.com/results?search_query=" + Uri.encode("${t.title} ${t.year} full movie")
        else -> "https://www.google.com/search?q=" + Uri.encode("watch ${t.title} ${t.year}")
    }
}

/** In the service's app if it takes the link, else in the browser. */
fun openOn(ctx: Context, service: String, t: Title) {
    val view = Intent(Intent.ACTION_VIEW, Uri.parse(searchUrl(service, t))).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    val inApp = APPS[service]?.let { pkg -> runCatching { ctx.startActivity(Intent(view).setPackage(pkg)) }.isSuccess } ?: false
    if (!inApp) runCatching { ctx.startActivity(view) }
}

private fun browse(ctx: Context, url: String) = runCatching { ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }

/** A service's colours for its badge. */
private fun brand(key: String): Pair<Color, Color> = when (key) {
    "netflix" -> Color(0xFFE50914) to Color.White
    "prime" -> Color(0xFF00A8E1) to Color.White
    "disney" -> Color(0xFF113CCF) to Color.White
    "hulu" -> Color(0xFF1CE783) to Color.Black
    "paramount" -> Color(0xFF0064FF) to Color.White
    "tubi" -> Color(0xFF7408FF) to Color.White
    "youtube" -> Color(0xFFFF0000) to Color.White
    "max" -> Color(0xFF002BE7) to Color.White
    "apple" -> Color(0xFF1C1C1E) to Color.White
    "peacock" -> Color(0xFF000000) to Color.White
    "pluto" -> Color(0xFFFFF200) to Color.Black
    "stream" -> Color(0xFF2E7D32) to Color.White
    "download" -> Color(0xFF1565C0) to Color.White
    else -> Color.Gray to Color.White
}

/** Where else a title streams: an outlined, unbranded badge. */
@Composable
fun OtherBadge(label: String) {
    Text(label, Modifier.clip(RoundedCornerShape(4.dp)).background(MaterialTheme.colorScheme.surfaceVariant).padding(horizontal = 5.dp, vertical = 1.dp),
        color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 10.sp, maxLines = 1)
}

@Composable
fun ServiceBadge(label: String, key: String) {
    val (bg, fg) = brand(key)
    Text(label, Modifier.clip(RoundedCornerShape(4.dp)).background(bg).padding(horizontal = 5.dp, vertical = 1.dp),
        color = fg, fontSize = 10.sp, fontWeight = FontWeight.Bold, maxLines = 1)
}

/** "123K", "1.2M". */
fun votes(n: Int) = when {
    n >= 1_000_000 -> "%.1fM".format(n / 1_000_000f)
    n >= 1000 -> "${n / 1000}K"
    else -> "$n"
}

@Composable
fun ImdbScore(t: Title, big: Boolean = false) {
    if (t.imdbRating <= 0f) return
    Row(verticalAlignment = Alignment.CenterVertically) {
        Icon(Icons.Filled.Star, null, Modifier.size(if (big) 18.dp else 14.dp), tint = Color(0xFFF5C518))
        Spacer(Modifier.width(3.dp))
        Text("%.1f".format(t.imdbRating), fontWeight = FontWeight.SemiBold,
            style = if (big) MaterialTheme.typography.titleMedium else MaterialTheme.typography.labelLarge)
        Text(" IMDb · ${votes(t.imdbVotes)}", color = MaterialTheme.colorScheme.onSurfaceVariant,
            style = if (big) MaterialTheme.typography.bodyMedium else MaterialTheme.typography.labelSmall)
    }
}

// ---------- the tab ----------

private const val SAVED = "saved"
/** Not on any of our services. */
private const val ELSEWHERE = "elsewhere"
/** your media server. */
private const val LOCAL = "local"
private val DECADES = listOf(2020, 2010, 2000, 1990, 1980, 1970, 1960)
private const val OLDER = -1
/** The Awards chip: what each choice keeps (wins are "Oscar: …", nominations "Oscar nominee: …"). */
private val AWARDS: Map<String, (Title) -> Boolean> = linkedMapOf(
    "Any award win" to { t -> t.wins > 0 },
    "Oscar winner" to { t -> t.awards.any { it.startsWith("Oscar:") } },
    "Oscar: Best Picture" to { t -> "Oscar: Best Picture" in t.awards },
    "Oscar nominated" to { t -> t.awards.any { it.startsWith("Oscar") } },
    "Golden Globe winner" to { t -> t.awards.any { it.startsWith("Golden Globe:") } },
    "BAFTA winner" to { t -> t.awards.any { it.startsWith("BAFTA:") } },
    "Emmy winner" to { t -> t.awards.any { it.startsWith("Emmy:") } },
    "Festival prize (Cannes, Venice, Berlin)" to { t -> t.awards.any { it.startsWith("Cannes:") || it.startsWith("Venice:") || it.startsWith("Berlin:") } },
)
private val SORTS = listOf("Popular", "IMDb rating", "Newest", "Most awards")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun WatchScreen(watch: Watch, query: String, list: androidx.compose.foundation.lazy.LazyListState = rememberLazyListState(),
                find: (() -> Unit)? = null, downloads: List<LaptopDownload> = emptyList(), refreshDownloads: suspend () -> Unit = {},
                open: (Title) -> Unit) {
    val scope = rememberCoroutineScope()
    val titles by watch.titles.collectAsStateWithLifecycle()
    val saved by watch.saved.collectAsStateWithLifecycle()
    val refreshing by watch.refreshing.collectAsStateWithLifecycle()
    val local by watch.local.collectAsStateWithLifecycle()
    val ws = Addons.current.watchSources
    val sourcesVersion = ws?.version?.collectAsStateWithLifecycle()?.value
    /** A service key, [SAVED], [LOCAL], [ELSEWHERE] (titles on none of your services), or null for everything on our services. */
    var service by rememberSaveable { mutableStateOf<String?>(null) }
    // No Watch list (a server without a TMDB key) but your own movies and shows: show those.
    var leftEmpty by rememberSaveable { mutableStateOf(false) }
    LaunchedEffect(titles.isEmpty(), refreshing, local?.isNotEmpty()) {
        if (!leftEmpty && titles.isEmpty() && !refreshing && local?.isNotEmpty() == true && service == null) { service = LOCAL; leftEmpty = true }
    }
    /** "movie", "tv" or null for both. */
    var kind by rememberSaveable { mutableStateOf<String?>(null) }
    /** Ticked genres, comma-separated; a title needs all of them (Horror + Comedy = horror comedies). */
    var genreList by rememberSaveable { mutableStateOf("") }
    val picked = remember(genreList) { genreList.split(',').filter { it.isNotEmpty() }.toSet() }
    /** First year of a decade (1980), [OLDER], or null for any. */
    var decade by rememberSaveable { mutableStateOf<Int?>(null) }
    var year by rememberSaveable { mutableStateOf<Int?>(null) }
    var award by rememberSaveable { mutableStateOf<String?>(null) }
    fun wanted(t: Title) = (kind == null || t.movie == (kind == "movie")) && t.genres.containsAll(picked) &&
        (award == null || AWARDS[award]?.invoke(t) == true) && when {
        year != null -> t.aired(year!!, year!!)
        decade == OLDER -> t.aired(0, 1959)
        decade != null -> t.aired(decade!!, decade!! + 9)
        else -> true
    }
    var sort by rememberSaveable { mutableStateOf(SORTS[0]) }
    LaunchedEffect(Unit) { watch.refresh(force = false) }
    LaunchedEffect(Unit) { if (MediaServer.configured) watch.refreshLocal(); ws?.refresh() }
    // While the add-on's first sweep runs, its list fills in.
    LaunchedEffect(service == ELSEWHERE) {
        while (service == ELSEWHERE && ws?.checking != null) { kotlinx.coroutines.delay(20_000); ws.refresh() }
    }
    // Local Media: downloads' progress, and the library when one finishes.
    val latestDownloads by rememberUpdatedState(downloads)
    LaunchedEffect(service == LOCAL) {
        while (service == LOCAL) {
            refreshDownloads()
            watch.refreshLocal()
            kotlinx.coroutines.delay(if (latestDownloads.any { !it.done }) 5_000 else 30_000)
        }
    }
    // To the top when a filter changes, but not on coming back to the tab (its place is kept).
    var filters by rememberSaveable { mutableStateOf("") }
    LaunchedEffect(service, kind, genreList, decade, year, award, sort, query) {
        val now = listOf(service, kind, genreList, decade, year, award, sort, query).joinToString("|")
        if (filters.isNotEmpty() && filters != now) list.scrollToItem(0)
        filters = now
    }

    // Searching: TMDB as well, for what the weekly list leaves out.
    var more by remember { mutableStateOf<List<Title>>(emptyList()) }
    var moreState by remember { mutableStateOf("") }        // "" idle, "…" searching, else an error
    LaunchedEffect(query) {
        more = emptyList(); moreState = ""
        val q = query.trim()
        if (q.length < 3 || !MediaServer.configured) return@LaunchedEffect
        kotlinx.coroutines.delay(600)                         // typing
        moreState = "…"
        watch.searchTmdb(q).fold({ more = it; moreState = "" }, { moreState = it.message ?: "TMDB search failed" })
    }
    val moreShown = remember(more, kind, genreList, decade, year) { more.filter { wanted(it) } }

    val genres = remember(titles) { titles.flatMap { it.genres }.groupingBy { it }.eachCount().entries.sortedByDescending { it.value }.map { it.key } }
    val shown = remember(titles, saved, service, kind, genreList, decade, year, award, sort, query, local, sourcesVersion) {
        val q = query.trim().lowercase()
        (if (service == LOCAL) watch.localTitles() else titles).asSequence()
            .filter {
                when (service) {
                    null -> it.onOurs || q.isNotEmpty()          // a search looks everywhere
                    SAVED -> it.id in saved
                    LOCAL -> true
                    ELSEWHERE -> !it.onOurs
                    else -> service in it.services
                }
            }
            .filter { wanted(it) }
            .filter { q.isEmpty() || it.title.lowercase().contains(q) || it.cast.any { c -> c.lowercase().contains(q) } || it.by.any { c -> c.lowercase().contains(q) } }
            .let { s ->
                when (sort) {
                    // Ratings with few votes swing wildly, so those go after the rest.
                    "IMDb rating" -> s.sortedWith(compareBy<Title>({ it.imdbVotes < 10_000 }, { -it.imdbRating }, { -it.imdbVotes }))
                    "Most awards" -> s.sortedWith(compareBy<Title>({ -it.wins }, { -it.awards.size }, { -it.popularity }))
                    "Newest" -> s.sortedWith(compareBy<Title>({ -(if (it.movie) it.year else maxOf(it.year, it.lastYear)) }, { -it.popularity }))
                    else -> if (service == LOCAL) s else s.sortedByDescending { it.popularity }   // Local Media: newest download first
                }
            }.toList()
    }

    PullToRefreshBox(isRefreshing = refreshing, onRefresh = { scope.launch { watch.refresh(force = true) } }) {
        LazyColumn(Modifier.fillMaxSize(), state = list) {
            item {
                Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (find != null) AssistChip(onClick = find, label = { Text("Find") }, leadingIcon = { Icon(Icons.Filled.Search, null, Modifier.size(16.dp)) })
                    FilterChip(service == null, { service = null }, { Text("All") })
                    FilterChip(service == SAVED, { service = if (service == SAVED) null else SAVED }, { Text("My list") },
                        leadingIcon = { Icon(Icons.Filled.Bookmark, null, Modifier.size(16.dp)) })
                    if (MediaServer.configured) FilterChip(service == LOCAL, { service = if (service == LOCAL) null else LOCAL }, { Text("Local Media") })
                    FilterChip(service == ELSEWHERE, { service = if (service == ELSEWHERE) null else ELSEWHERE }, { Text(ws?.chipLabel ?: "Elsewhere") })
                    watch.services.forEach { s -> FilterChip(service == s.key, { service = if (service == s.key) null else s.key }, { Text(s.label) }) }
                }
                if (service == ELSEWHERE) ws?.checking?.let { checking ->
                    Text(checking, Modifier.padding(horizontal = 16.dp, vertical = 2.dp),
                        style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    FilterChip(kind == "movie", { kind = if (kind == "movie") null else "movie" }, { Text("Movies") })
                    FilterChip(kind == "tv", { kind = if (kind == "tv") null else "tv" }, { Text("Shows") })
                    GenreChip(genres, picked) { genreList = it.joinToString(",") }
                    MenuChip(award ?: "Awards", award != null, listOf("Any") + AWARDS.keys) { a -> award = a.takeIf { it != "Any" } }
                    MenuChip(when (decade) { null -> "Decade"; OLDER -> "Before 1960"; else -> "${decade}s" }, decade != null,
                        listOf("Any decade") + DECADES.map { "${it}s" } + "Before 1960") { d ->
                        decade = when (d) { "Any decade" -> null; "Before 1960" -> OLDER; else -> d.dropLast(1).toInt() }
                        year = null
                    }
                    decade?.takeIf { it != OLDER }?.let { d ->
                        val thisYear = java.util.Calendar.getInstance().get(java.util.Calendar.YEAR)
                        MenuChip(year?.toString() ?: "Any year", year != null,
                            listOf("All of the ${d}s") + (d..minOf(d + 9, thisYear)).map { it.toString() }) { y -> year = y.toIntOrNull() }
                    }
                    MenuChip(sort, sort != SORTS[0], SORTS) { sort = it }
                }
            }
            if (service == LOCAL) {
                val active = downloads.filter { !it.done }
                if (active.isNotEmpty()) item {
                    Text("Downloading", Modifier.padding(start = 16.dp, top = 8.dp), style = MaterialTheme.typography.titleSmall)
                }
                items(active, key = { "dl-" + it.infoHash }) { d -> DownloadRow(d) }
                if (watch.localError != null) item {
                    Text("Couldn't read ${Addons.current.mediaServerName}'s library: ${watch.localError}", Modifier.padding(16.dp), color = MaterialTheme.colorScheme.error)
                }
            }
            if (shown.isEmpty() && (query.isBlank() || moreShown.isEmpty())) item {
                Text(when {
                    service == LOCAL -> if (local == null) "Loading…" else if (watch.localError != null) "" else
                        "Nothing on ${Addons.current.mediaServerName} yet."
                    titles.isEmpty() -> if (refreshing) "Loading…" else "No list yet. Pull down to refresh."
                    service == SAVED && saved.isEmpty() -> "Nothing saved yet. Open a title and tap Save."
                    service == ELSEWHERE -> "Nothing yet: the server's Watch list needs a rebuild."
                    else -> "Nothing matches."
                }, Modifier.padding(16.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            items(shown, key = { it.id }) { t ->
                val note = if (service == ELSEWHERE) ws?.note(t, t.id in saved) else null
                TitleRow(watch, t, t.id in saved, note, onLaptop = service != LOCAL && local?.let { watch.localFor(t) } != null, use = ws?.use(t, t.id in saved).orEmpty()) { open(t) }
            }
            if (query.trim().length >= 3 && MediaServer.configured && (moreShown.isNotEmpty() || moreState.isNotEmpty())) {
                item {
                    Text("More from TMDB", Modifier.padding(start = 16.dp, top = 12.dp), style = MaterialTheme.typography.titleSmall)
                    Text(when (moreState) {
                        "…" -> "Searching…"
                        "" -> "Not in the weekly list (it keeps each service's most popular titles)."
                        else -> moreState
                    }, Modifier.padding(start = 16.dp, bottom = 4.dp), style = MaterialTheme.typography.labelSmall,
                        color = if (moreState.length > 1) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant)
                }
                items(moreShown, key = { "tmdb-" + it.id }) { t ->
                    TitleRow(watch, t, t.id in saved, onLaptop = local?.let { watch.localFor(t) } != null, use = ws?.use(t, t.id in saved).orEmpty()) { open(t) }
                }
            }
            if (watch.updated > 0 && shown.isNotEmpty()) item {
                Text(if (service == LOCAL) "${shown.size} on ${Addons.current.mediaServerName}" + Addons.current.watchHint("local") +
                    (watch.laptopFree?.let { " · ${gb(it)} free" } ?: "")
                    else "${shown.size} titles · updated ${ago(watch.updated)} · " + watch.attribution.ifEmpty { "from TMDB (JustWatch) and IMDb" } +
                    when (service) {
                        SAVED -> Addons.current.watchHint("saved")
                        ELSEWHERE -> Addons.current.watchHint("elsewhere")
                        else -> ""
                    }, Modifier.padding(16.dp),
                    style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

/** Genres to tick, several at once; the menu stays open while ticking. */
@Composable
private fun GenreChip(genres: List<String>, picked: Set<String>, set: (Set<String>) -> Unit) {
    var open by remember { mutableStateOf(false) }
    val label = when (picked.size) { 0 -> "Genre"; 1 -> picked.first(); 2 -> picked.joinToString(" + "); else -> "${picked.size} genres" }
    Box {
        FilterChip(picked.isNotEmpty(), { open = true }, { Text(label) }, trailingIcon = { Icon(Icons.Filled.ArrowDropDown, null, Modifier.size(18.dp)) })
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            if (picked.isNotEmpty()) DropdownMenuItem(text = { Text("Clear (any genre)") }, onClick = { set(emptySet()); open = false })
            genres.forEach { g ->
                DropdownMenuItem(text = { Text(g) }, onClick = { set(if (g in picked) picked - g else picked + g) },
                    leadingIcon = { Checkbox(checked = g in picked, onCheckedChange = null) })
            }
        }
    }
}

@Composable
private fun MenuChip(label: String, selected: Boolean, options: List<String>, pick: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        FilterChip(selected, { open = true }, { Text(label) }, trailingIcon = { Icon(Icons.Filled.ArrowDropDown, null, Modifier.size(18.dp)) })
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            options.forEach { o -> DropdownMenuItem(text = { Text(o) }, onClick = { pick(o); open = false }) }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun TitleRow(watch: Watch, t: Title, saved: Boolean, note: String? = null, onLaptop: Boolean = false,
             /** The add-on's recommendation for a title on none of our services: "stream", "download" or "". */
             use: String = "", open: () -> Unit) {
    val seenIds by watch.seen.collectAsStateWithLifecycle()
    Row(Modifier.fillMaxWidth().clickable(onClick = open).padding(horizontal = 16.dp, vertical = 8.dp)) {
        Poster(watch.poster(t), Modifier.width(64.dp).height(96.dp))
        Column(Modifier.weight(1f).padding(start = 12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(t.title, Modifier.weight(1f, fill = false), style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                if (saved) Icon(Icons.Filled.Bookmark, "Saved", Modifier.padding(start = 4.dp).size(16.dp), tint = MaterialTheme.colorScheme.primary)
                if (t.id in seenIds) Icon(Icons.Filled.CheckCircle, "Seen", Modifier.padding(start = 4.dp).size(16.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Text(listOf(t.years, if (t.movie) "Movie" else "Show", t.length, t.rated).filter { it.isNotEmpty() }.joinToString(" · "),
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Text(t.genres.take(3).joinToString(", "), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
            Spacer(Modifier.height(4.dp))
            ImdbScore(t)
            Spacer(Modifier.height(4.dp))
            if (note != null) Text(note, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary, maxLines = 1,
                overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(bottom = 4.dp))
            FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                if (onLaptop || t.localOnly) OtherBadge("On " + Addons.current.mediaServerName)
                t.services.forEach { s -> ServiceBadge(watch.service(s)?.label ?: s, s) }
                // On our services too, once the add-on has checked it.
                if (t.onOurs) when (use) {
                    "stream" -> ServiceBadge("▶ Stream", "stream")
                    "download" -> ServiceBadge("↓ Download", "download")
                }
                if (!t.onOurs && !t.localOnly) {
                    when (use) {
                        "stream" -> ServiceBadge("▶ Stream", "stream")
                        "download" -> ServiceBadge("↓ Download", "download")
                        else -> ServiceBadge(Addons.current.watchSources?.chipLabel ?: "Elsewhere", "")
                    }
                    t.elsewhere.take(2).forEach { e -> OtherBadge(e) }
                }
            }
        }
    }
}

@Composable
private fun DownloadRow(d: LaptopDownload) {
    Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 6.dp)) {
        Text(d.name, style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
        LinearProgressIndicator(progress = { d.progress }, Modifier.fillMaxWidth().padding(vertical = 4.dp))
        Text("${(d.progress * 100).toInt()}%" + (if (d.speed > 0) " · ${gb(d.speed, mb = true)}/s" else "") +
            if (d.state.startsWith("stalled") || d.state == "metaDL") " · waiting for peers" else "",
            style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

/** "1.5 GB", or "2.3 MB" with [mb]. */
fun gb(bytes: Long, mb: Boolean = false) = if (mb || bytes < 1_000_000_000L) "%.1f MB".format(bytes / 1e6) else "%.1f GB".format(bytes / 1e9)

@Composable
private fun Poster(url: String?, modifier: Modifier) {
    Box(modifier.clip(RoundedCornerShape(8.dp)).background(MaterialTheme.colorScheme.surfaceVariant)) {
        if (url != null) AsyncImage(url, null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
    }
}

/** A title's page: its details, and buttons to open it in each service it's on. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun TitleScreen(watch: Watch, t: Title, downloads: List<LaptopDownload> = emptyList()) {
    val ctx = LocalContext.current
    val local by watch.local.collectAsStateWithLifecycle()
    val saved by watch.saved.collectAsStateWithLifecycle()
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        watch.backdrop(t)?.let { AsyncImage(it, null, Modifier.fillMaxWidth().aspectRatio(16f / 9f), contentScale = ContentScale.Crop) }
        Column(Modifier.padding(16.dp)) {
            Row {
                if (watch.backdrop(t) == null) Poster(watch.poster(t), Modifier.width(96.dp).height(144.dp).padding(end = 12.dp))
                Column {
                    Text(t.title, style = MaterialTheme.typography.headlineSmall)
                    Text(listOf(t.years, if (t.movie) "Movie" else "Show", t.length, t.rated).filter { it.isNotEmpty() }.joinToString(" · "),
                        style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Text(t.genres.joinToString(", "), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Spacer(Modifier.height(6.dp))
                    ImdbScore(t, big = true)
                }
            }
            Spacer(Modifier.height(16.dp))
            val onLaptop = local?.let { watch.localFor(t) }
            if (onLaptop != null) LocalCard(watch, onLaptop)
            if (!t.onOurs && !t.localOnly) {
                Text("Not on any of your services", style = MaterialTheme.typography.titleSmall)
                Text(if (t.elsewhere.isEmpty()) "Not streaming anywhere in the US right now." else "Elsewhere: " + t.elsewhere.joinToString(", "),
                    style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Addons.current.watchSources?.Card(watch, t, t.id in saved, onLaptop != null, downloads)
            }
            t.services.forEach { s ->
                val label = watch.service(s)?.label ?: s
                val (bg, fg) = brand(s)
                Button(onClick = { openOn(ctx, s, t) }, Modifier.fillMaxWidth().padding(vertical = 3.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = bg, contentColor = fg)) {
                    Icon(Icons.Filled.PlayArrow, null, Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text("Watch on $label")
                }
            }
            FlowRow(Modifier.fillMaxWidth().padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (!t.localOnly) OutlinedButton(onClick = { watch.toggleSaved(t) }) {
                    Icon(if (t.id in saved) Icons.Filled.Bookmark else Icons.Filled.BookmarkBorder, null, Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text(if (t.id in saved) "Saved" else "Save")
                }
                val seenIds by watch.seen.collectAsStateWithLifecycle()
                OutlinedButton(onClick = { watch.toggleSeen(t) }) {
                    Icon(if (t.id in seenIds) Icons.Filled.CheckCircle else Icons.Outlined.CheckCircle, null, Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text(if (t.id in seenIds) "Seen" else "Mark seen")
                }
                if (t.trailer.isNotEmpty()) OutlinedButton(onClick = { openYouTube(ctx, t.trailer) }) {
                    Icon(Icons.Filled.SmartDisplay, null, Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text("Trailer")
                }
            }
            // On your services: the add-on's options as well.
            Addons.current.watchSources?.takeIf { t.onOurs }?.let { ws ->
                Text("Or through your server", Modifier.padding(top = 16.dp), style = MaterialTheme.typography.titleSmall)
                ws.Card(watch, t, t.id in saved, onLaptop != null, downloads)
            }
            if (t.overview.isNotEmpty()) Text(t.overview, Modifier.padding(top = 16.dp), style = MaterialTheme.typography.bodyLarge)
            if (t.by.isNotEmpty()) Detail(if (t.movie) "Directed by" else "Created by", t.by.joinToString(", "))
            if (t.cast.isNotEmpty()) Detail("Starring", t.cast.joinToString(", "))
            if (t.awards.isNotEmpty()) {
                val (won, nom) = t.awards.partition { !it.contains(" nominee:") }
                if (won.isNotEmpty()) Detail("Won", won.joinToString("\n"))
                if (nom.isNotEmpty()) Detail("Nominated", nom.joinToString("\n") { it.replace(" nominee:", ":") })
            }
            Spacer(Modifier.height(12.dp))
            if (t.imdb.isNotEmpty()) TextButton(onClick = { browse(ctx, "https://www.imdb.com/title/${t.imdb}/") }) {
                Text("IMDb page")
                Spacer(Modifier.width(4.dp))
                Icon(Icons.AutoMirrored.Filled.OpenInNew, null, Modifier.size(16.dp))
            }
            // TMDB's where-to-watch page links straight to the title in each service (the buttons above search for it).
            if (!t.localOnly) TextButton(onClick = { browse(ctx, "https://www.themoviedb.org/${if (t.movie) "movie" else "tv"}/${t.tmdbId}/watch?locale=US") }) {
                Text("Direct links to watch (TMDB)")
                Spacer(Modifier.width(4.dp))
                Icon(Icons.AutoMirrored.Filled.OpenInNew, null, Modifier.size(16.dp))
            }
        }
    }
}

/** Your media server's copy: play it here. */
@Composable
private fun LocalCard(watch: Watch, item: LocalItem) {
    val ctx = LocalContext.current
    var eps by remember(item.id) { mutableStateOf<List<LocalEpisode>?>(null) }
    var error by remember(item.id) { mutableStateOf<String?>(null) }
    if (!item.movie) LaunchedEffect(item.id) { watch.episodes(item).fold({ eps = it }, { error = it.message }) }
    Card(Modifier.fillMaxWidth().padding(vertical = 8.dp)) {
        Column(Modifier.padding(12.dp)) {
            Text("On " + Addons.current.mediaServerName, style = MaterialTheme.typography.titleSmall)
            Addons.current.watchHint("local-card").takeIf { it.isNotEmpty() }?.let {
                Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            if (item.movie) Button(onClick = { playVideo(ctx, item.url, item.name, item.id) }, Modifier.padding(top = 6.dp)) {
                Icon(Icons.Filled.PlayArrow, null, Modifier.size(18.dp)); Spacer(Modifier.width(6.dp)); Text("Play on this phone")
            } else {
                error?.let { Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall) }
                if (eps == null && error == null) Text("Loading episodes…", style = MaterialTheme.typography.bodySmall)
                eps?.forEach { e ->
                    Row(Modifier.fillMaxWidth().clickable { playVideo(ctx, e.url, "${item.name} · S${e.season}E${e.episode}", e.id) }.padding(vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Filled.PlayArrow, null, Modifier.size(18.dp), tint = MaterialTheme.colorScheme.primary)
                        Text("S${e.season} E${e.episode} · ${e.name}", Modifier.weight(1f).padding(start = 8.dp), style = MaterialTheme.typography.bodyMedium,
                            maxLines = 1, overflow = TextOverflow.Ellipsis)
                        if (e.secs > 0) Text(mins(e.secs), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
                if (eps?.isEmpty() == true) Text("No episode files yet (still downloading?).", style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}

/** [private]: a stream, not a file on your server: nothing remembered (see VideoActivity). */
fun playVideo(ctx: Context, url: String, title: String, id: String, private: Boolean = false) {
    ctx.startActivity(Intent(ctx, VideoActivity::class.java).putExtra("url", MediaServer.localize(url)).putExtra("title", title).putExtra("id", id)
        .putExtra("private", private))
}

@Composable
private fun Detail(label: String, text: String) {
    Text(label, Modifier.padding(top = 12.dp), style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary)
    Text(text, style = MaterialTheme.typography.bodyMedium)
}
