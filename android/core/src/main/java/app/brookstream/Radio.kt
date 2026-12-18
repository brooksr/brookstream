package app.brookstream

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

/** A live station. [id] is "radio:soma:<channel>" or "radio:rb:<Radio Browser UUID>". */
data class Station(
    val id: String,
    val name: String,
    val url: String,
    val logo: String,
    /** Genres, comma-separated. */
    val tags: String,
    val about: String = "",
    /** HLS (.m3u8) rather than a plain Icecast/Shoutcast stream. */
    val hls: Boolean = false,
    /** "MP3 128k" and the like. */
    val quality: String = "",
) {
    fun toJson(): JSONObject = JSONObject().put("id", id).put("name", name).put("url", url).put("logo", logo).put("tags", tags)
        .put("about", about).put("hls", hls).put("quality", quality)

    companion object {
        const val PREFIX = "radio:"

        /**
         * The song from a stream's StreamTitle, readable. iHeartRadio's stations (KIIS FM and others) pack
         * tags into it: `Ariana Grande - text="Hate That I Made You Love Me" song_spot="M" MediaBaseId="…"`;
         * that becomes "Ariana Grande - Hate That I Made You Love Me". Other key="value" tags are dropped.
         */
        fun song(raw: String?): String? {
            var t = raw?.trim() ?: return null
            Regex("""\btext="([^"]*)"""").find(t)?.let { m ->
                val artist = t.substring(0, m.range.first).trim().trimEnd('-', ' ')
                t = listOf(artist, m.groupValues[1].trim()).filter { it.isNotEmpty() }.joinToString(" - ")
            }
            t = t.replace(Regex("""\s*\b\w+="[^"]*""""), "").trim().trim('-', ' ')
            return t.takeIf { it.isNotEmpty() }
        }
        fun from(j: JSONObject) = Station(j.getString("id"), j.optString("name"), j.optString("url"), j.optString("logo"),
            j.optString("tags"), j.optString("about"), j.optBoolean("hls"), j.optString("quality"))
    }
}

/**
 * Internet radio: SomaFM's channels (listener-supported, no ads) and the
 * stations in Radio Browser (radio-browser.info, a free community directory
 * of ~50,000; no key, but it asks apps to say who they are and to report
 * plays). Favorites and recently played stations stay on the phone.
 */
class Radio(context: Context) {
    private val file = File(context.filesDir, "radio.json")

    private val _favorites = MutableStateFlow<List<Station>>(emptyList())
    val favorites: StateFlow<List<Station>> = _favorites.asStateFlow()
    private val _recent = MutableStateFlow<List<Station>>(emptyList())
    val recent: StateFlow<List<Station>> = _recent.asStateFlow()

    /** Every station seen this run, so a picked ID (from Android Auto, say) can be played. */
    private val known = mutableMapOf<String, Station>()
    private var soma: List<Station>? = null
    private var local: List<Station>? = null

    init {
        runCatching { JSONObject(file.readText()) }.getOrNull()?.let { j ->
            fun list(k: String) = j.optJSONArray(k)?.let { a -> (0 until a.length()).map { Station.from(a.getJSONObject(it)) } }.orEmpty()
            _favorites.value = list("favorites")
            _recent.value = list("recent")
            (_favorites.value + _recent.value).forEach { known[it.id] = it }
        }
    }

    private fun save() {
        val j = JSONObject().put("favorites", JSONArray(_favorites.value.map { it.toJson() }))
            .put("recent", JSONArray(_recent.value.map { it.toJson() }))
        val tmp = File(file.path + ".tmp")
        tmp.writeText(j.toString())
        tmp.renameTo(file)
    }

    fun station(id: String): Station? = known[id]

    fun isFavorite(id: String) = _favorites.value.any { it.id == id }

    fun toggleFavorite(s: Station) {
        _favorites.value = if (isFavorite(s.id)) _favorites.value.filter { it.id != s.id } else _favorites.value + s
        save()
    }

    /** Remembers [s] as just played, and tells Radio Browser (its popularity counts come from these). */
    suspend fun played(s: Station) = withContext(Dispatchers.IO) {
        _recent.value = (listOf(s) + _recent.value.filter { it.id != s.id }).take(12)
        save()
        if (s.id.startsWith("radio:rb:")) browser("/json/url/" + s.id.removePrefix("radio:rb:"))
    }

    // ---------- SomaFM ----------

    /** SomaFM's channels, most listened first. */
    suspend fun somaFm(): List<Station>? = withContext(Dispatchers.IO) {
        soma?.let { return@withContext it }
        val a = text("https://somafm.com/channels.json")?.let { runCatching { JSONObject(it).getJSONArray("channels") }.getOrNull() }
            ?: return@withContext null
        (0 until a.length()).map { a.getJSONObject(it) }
            .sortedByDescending { it.optString("listeners").toIntOrNull() ?: 0 }
            .map { c ->
                val id = c.getString("id")
                // The 128k MP3 on ice2 plays for every channel (checked 2026-11-02); the .pls playlists name the same.
                Station("radio:soma:$id", c.optString("title"), "https://ice2.somafm.com/$id-128-mp3",
                    c.optString("xlimage").ifEmpty { c.optString("largeimage") }, c.optString("genre").replace('|', ','),
                    c.optString("description"), quality = "MP3 128k")
            }
            .also { list -> soma = list; list.forEach { known[it.id] = it } }
    }

    // ---------- Radio Browser ----------

    private val servers = listOf("de1", "nl1", "at1", "de2", "fi1")

    private fun browser(path: String): String? {
        for (s in servers) text("https://$s.api.radio-browser.info$path")?.let { return it }
        return null
    }

    private fun stations(path: String): List<Station>? =
        browser(path)?.let { runCatching { JSONArray(it) }.getOrNull() }?.let { parse(it) }

    private fun parse(a: JSONArray, filtered: Boolean = true, keep: (JSONObject) -> Boolean = { true }): List<Station> {
        val seen = mutableSetOf<String>()
        return (0 until a.length()).map { a.getJSONObject(it) }
            .filter(keep)
            .filter { !filtered || wanted(it) }
            .filter { it.optString("url_resolved").startsWith("http") && it.optInt("lastcheckok", 1) == 1 }
            .filter { seen.add(it.optString("name").trim().lowercase()) }   // the same station listed twice
            .map { r ->
                val codec = r.optString("codec").takeIf { it.isNotEmpty() && it != "UNKNOWN" }
                val kbps = r.optInt("bitrate").takeIf { it > 0 }?.let { "${it}k" }
                Station("radio:rb:" + r.getString("stationuuid"), r.optString("name").trim(), r.optString("url_resolved"),
                    r.optString("favicon"), r.optString("tags"), hls = r.optInt("hls") == 1,
                    quality = listOfNotNull(codec, kbps).joinToString(" "))
            }
            .also { list -> list.forEach { known[it.id] = it } }
    }

    /**
     * No religious stations and nothing in another language. Radio Browser's language field is often empty
     * (or wrong), so the name and tags are checked too: words like "christian" or "gospel", the big religious
     * networks by name, Spanish-language formats, and names in another script.
     */
    private fun wanted(r: JSONObject): Boolean {
        val name = r.optString("name").lowercase()
        val tags = r.optString("tags").lowercase()
        val langs = r.optString("language").lowercase().split(',').map { it.trim() }.filter { it.isNotEmpty() }
        if (langs.isNotEmpty() && langs.none { it in english }) return false   // "english,spanish": the name and tags decide
        val text = "$name,$tags"
        if (religious.containsMatchIn(text) || foreign.containsMatchIn(text)) return false
        // Chinese, Cyrillic, Arabic, Hebrew, Devanagari and the like: not English.
        if (name.any { Character.isLetter(it) && Character.UnicodeScript.of(it.code) != Character.UnicodeScript.LATIN }) return false
        return true
    }

    private val english = setOf("english", "american english", "american", "en", "eng", "us english", "british english")
    private val religious = Regex(
        """christian|religio|gospel|catholic|worship|bible|church|sermon|ministries|jesus|\bgod\b|praise|evangel|""" +
            """pastor|prayer|hymn|devotion|\bfaith|adventist|\blds\b|islam|quran|koran|muslim|torah|jewish|hindu|bhajan|""" +
            """k-?love|\bair ?1\b|ewtn|relevant radio|family radio|radio maria|moody radio|salem media|way-?fm|calvary|bott radio|""" +
            """\bccm\b|spirit fm|\bjoy fm|\bhis radio|positive hits|\bklove""")
    private val foreign = Regex(
        """spanish|espa[nñ]ol|latino|latina|\blatin\b|regional mexican|mexican|tejano|banda|ranchera|norte[nñ]o|""" +
            """grupera|cumbia|reggaeton|salsa|bachata|noticias|\bradio la\b|^la |\bla mega|\bla raza|""" +
            """chinese|korean|vietnam|filipino|tagalog|punjabi|hindi|bollywood|\bdesi\b|persian|farsi|armenian|russian|""" +
            """polish|portugu|brasil|brazil|french|fran[cç]ais|german|deutsch|italian|italiano|arabic|japanese|j-pop|k-pop""")

    private fun q(s: String) = URLEncoder.encode(s, "UTF-8")
    private val common = "&hidebroken=true&order=clickcount&reverse=true"

    suspend fun search(term: String): List<Station>? = withContext(Dispatchers.IO) {
        stations("/json/stations/search?name=${q(term.trim())}&limit=150$common")?.take(60)
    }

    suspend fun genre(tag: String): List<Station>? = withContext(Dispatchers.IO) {
        stations("/json/stations/search?tag=${q(tag)}&limit=150$common")?.take(60)
    }

    /** The most played stations in the US. */
    suspend fun popular(): List<Station>? = withContext(Dispatchers.IO) {
        stations("/json/stations/search?countrycode=US&limit=150$common")?.take(60)
    }

    /**
     * Stations near home ([Addons.home]: within 150 km, from its region's list, most played first), or with no
     * home set, the most played in the phone's country. Radio Browser's own distance search ignores the
     * distance, and many listed stations are online-only streams with no place.
     */
    suspend fun local(): List<Station>? = withContext(Dispatchers.IO) {
        local?.let { return@withContext it }
        val home = Addons.current.home
        val country = java.util.Locale.getDefault().country.ifEmpty { "US" }
        val filter = home?.radioFilter?.takeIf { it.isNotBlank() } ?: "countrycode=$country"
        val a = browser("/json/stations/search?$filter&limit=500$common")
            ?.let { runCatching { JSONArray(it) }.getOrNull() } ?: return@withContext null
        parse(a) { r ->
            val la = r.optDouble("geo_lat", Double.NaN)
            val lo = r.optDouble("geo_long", Double.NaN)
            !r.optString("name").startsWith("SomaFM") &&
                (home == null || (!la.isNaN() && !lo.isNaN() && km(home.latitude, home.longitude, la, lo) < 150))
        }.take(60).also { local = it }
    }

    // ---------- Find (Radio tab): Radio Browser with every filter, and Radio Garden ----------

    /**
     * Radio Browser's search with its own filters. Blank values are left out. [order]: clickcount, votes, clicktrend or name.
     * [englishOnly]: the tab's usual rule (no other languages, no religious stations); off lets everything through.
     */
    suspend fun find(name: String, tag: String, country: String, language: String, codec: String, bitrateMin: Int, order: String,
                     englishOnly: Boolean): List<Station>? = withContext(Dispatchers.IO) {
        val p = buildList {
            if (name.isNotBlank()) add("name=" + q(name.trim()))
            if (tag.isNotBlank()) add("tag=" + q(tag.trim().lowercase()))
            if (country.isNotBlank()) add("countrycode=$country")
            if (language.isNotBlank()) add("language=" + q(language))
            if (codec.isNotBlank()) add("codec=" + q(codec))
            if (bitrateMin > 0) add("bitrateMin=$bitrateMin")
            add("order=$order"); add("reverse=${order != "name"}"); add("hidebroken=true"); add("limit=300")
        }.joinToString("&")
        browser("/json/stations/search?$p")?.let { runCatching { JSONArray(it) }.getOrNull() }?.let { parse(it, filtered = englishOnly) }?.take(150)
    }

    /** A city or town on Radio Garden's globe, holding stations. */
    data class Place(val id: String, val title: String, val country: String, val count: Int)

    private fun gardenStation(page: JSONObject): Station? {
        val id = page.optString("url").substringAfterLast('/').takeIf { it.isNotEmpty() } ?: return null
        val where = page.optJSONObject("place")?.optString("title").orEmpty().let { c ->
            listOf(c, page.optJSONObject("country")?.optString("title").orEmpty()).filter { it.isNotEmpty() }.distinct().joinToString(", ")
        }.ifEmpty { page.optString("subtitle") }
        return Station("radio:rg:$id", page.optString("title"), "https://radio.garden/api/ara/content/listen/$id/channel.mp3", "",
            where, about = "Radio Garden", quality = "Radio Garden").also { known[it.id] = it }
    }

    /** Radio Garden's search: stations, and places whose stations can be listed with [gardenPlace]. */
    suspend fun gardenSearch(term: String): Pair<List<Station>, List<Place>>? = withContext(Dispatchers.IO) {
        val raw = text("https://radio.garden/api/search?q=" + q(term.trim())) ?: return@withContext null
        runCatching {
            val hits = JSONObject(raw).getJSONObject("hits").getJSONArray("hits")
            val stations = mutableListOf<Station>(); val places = mutableListOf<Place>()
            for (i in 0 until hits.length()) {
                val src = hits.getJSONObject(i).getJSONObject("_source")
                val page = src.optJSONObject("page") ?: continue
                when (src.optString("type")) {
                    "channel" -> gardenStation(page)?.let { stations += it }
                    "place" -> places += Place(page.optString("url").substringAfterLast('/'), page.optString("title"),
                        page.optString("subtitle"), page.optInt("count"))
                }
            }
            stations to places
        }.getOrNull()
    }

    /** Every station Radio Garden lists in [placeId]. */
    suspend fun gardenPlace(placeId: String): List<Station>? = withContext(Dispatchers.IO) {
        val raw = text("https://radio.garden/api/ara/content/page/$placeId/channels") ?: return@withContext null
        runCatching {
            val content = JSONObject(raw).getJSONObject("data").getJSONArray("content")
            (0 until content.length()).flatMap { i ->
                val items = content.getJSONObject(i).optJSONArray("items") ?: return@flatMap emptyList()
                (0 until items.length()).mapNotNull { k -> items.getJSONObject(k).optJSONObject("page")?.let { gardenStation(it) } }
            }
        }.getOrNull()
    }

    private fun km(a: Double, b: Double, c: Double, d: Double): Double {
        val r = Math.toRadians(c - a)
        val s = Math.toRadians(d - b)
        val h = Math.sin(r / 2).let { it * it } + Math.cos(Math.toRadians(a)) * Math.cos(Math.toRadians(c)) * Math.sin(s / 2).let { it * it }
        return 6371 * 2 * Math.asin(Math.sqrt(h))
    }

    private fun text(url: String): String? = runCatching {
        val c = URL(url).openConnection() as HttpURLConnection
        c.connectTimeout = 6000
        c.readTimeout = 12000
        c.setRequestProperty("User-Agent", Repo.USER_AGENT)
        try { if (c.responseCode == 200) c.inputStream.bufferedReader().readText() else null } finally { c.disconnect() }
    }.getOrNull()
}
