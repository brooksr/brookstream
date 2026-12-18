package app.brookstream

import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.net.Uri
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import kotlin.random.Random

// ---------- generated noise ----------

enum class NoiseKind(val label: String, val about: String) {
    White("White", "Even hiss; masks speech and traffic."),
    Pink("Pink", "Softer, like steady rain or wind."),
    Brown("Brown", "Deep rumble, like a waterfall or distant thunder."),
}

/**
 * Noise made on the phone (no download, no stream): white, pink or brown, with a softness (low-pass),
 * volume and sleep timer. Softness and volume can change while it plays. One generator at a time.
 */
object Noise {
    private val _playing = MutableStateFlow<NoiseKind?>(null)
    val playing: StateFlow<NoiseKind?> = _playing.asStateFlow()
    /** Seconds left on the timer, or 0 for none. */
    private val _left = MutableStateFlow(0)
    val left: StateFlow<Int> = _left.asStateFlow()

    @Volatile private var softness = 0.5f
    @Volatile private var track: AudioTrack? = null
    @Volatile private var run = 0
    private const val RATE = 22050

    fun setSoftness(v: Float) { softness = v }
    fun setVolume(v: Float) { track?.setVolume(v.coerceIn(0f, 1f)) }

    /** Plays [kind]; [minutes] of 0 means until stopped. Replaces any noise already playing. */
    fun start(kind: NoiseKind, soft: Float, volume: Float, minutes: Int) {
        stop()
        softness = soft
        val id = ++run
        val size = maxOf(AudioTrack.getMinBufferSize(RATE, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT), RATE / 2)
        val t = AudioTrack.Builder()
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build())
            .setAudioFormat(AudioFormat.Builder().setSampleRate(RATE).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
            .setBufferSizeInBytes(size).setTransferMode(AudioTrack.MODE_STREAM).build()
        t.setVolume(volume.coerceIn(0f, 1f))
        track = t
        _playing.value = kind
        _left.value = minutes * 60
        val deadline = if (minutes > 0) System.currentTimeMillis() + minutes * 60_000L else Long.MAX_VALUE
        Thread({
            val buf = ShortArray(RATE / 10)
            var b0 = 0f; var b1 = 0f; var b2 = 0f; var b3 = 0f; var b4 = 0f; var b5 = 0f; var b6 = 0f
            var brown = 0f
            var lp = 0f
            t.play()
            while (run == id) {
                val now = System.currentTimeMillis()
                if (now >= deadline) break
                if (minutes > 0) _left.value = ((deadline - now) / 1000).toInt() + 1
                // 0 = bright, 1 = very soft
                val a = 1f - softness * 0.95f
                for (i in buf.indices) {
                    val w = Random.nextFloat() * 2f - 1f
                    val x = when (kind) {
                        NoiseKind.White -> w
                        NoiseKind.Pink -> {   // Paul Kellet's economy filter
                            b0 = 0.99886f * b0 + w * 0.0555179f; b1 = 0.99332f * b1 + w * 0.0750759f
                            b2 = 0.96900f * b2 + w * 0.1538520f; b3 = 0.86650f * b3 + w * 0.3104856f
                            b4 = 0.55000f * b4 + w * 0.5329522f; b5 = -0.7616f * b5 - w * 0.0168980f
                            val p = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + w * 0.5362f) * 0.11f
                            b6 = w * 0.115926f
                            p
                        }
                        NoiseKind.Brown -> { brown = (brown + 0.02f * w) / 1.02f; brown * 3.5f }
                    }
                    lp += a * (x - lp)
                    buf[i] = (lp.coerceIn(-1f, 1f) * 0.6f * Short.MAX_VALUE).toInt().toShort()
                }
                if (t.write(buf, 0, buf.size) < 0) break   // write blocks, which paces the loop
            }
            runCatching { t.stop() }
            t.release()
            if (run == id) { track = null; _playing.value = null; _left.value = 0 }
        }, "noise").start()
    }

    fun stop() {
        run++
        track = null
        _playing.value = null
        _left.value = 0
    }
}

// ---------- Internet Archive (free audio, with torrents) ----------

/** An audio item on the Internet Archive; every item there has a .torrent of its files. */
data class ArchiveItem(val id: String, val title: String, val by: String, val downloads: Int) {
    val page get() = "https://archive.org/details/$id"
    val torrent get() = "https://archive.org/download/$id/${id}_archive.torrent"
}

object Archive {
    suspend fun search(term: String): List<ArchiveItem>? = withContext(Dispatchers.IO) {
        val q = URLEncoder.encode("(${term.trim()}) AND mediatype:audio", "UTF-8")
        val url = "https://archive.org/advancedsearch.php?q=$q&fl[]=identifier&fl[]=title&fl[]=creator&fl[]=downloads" +
            "&sort[]=downloads+desc&rows=40&output=json"
        val text = runCatching {
            val c = URL(url).openConnection() as HttpURLConnection
            c.connectTimeout = 8000
            c.readTimeout = 15000
            c.setRequestProperty("User-Agent", Repo.USER_AGENT)
            try { if (c.responseCode == 200) c.inputStream.bufferedReader().readText() else null } finally { c.disconnect() }
        }.getOrNull() ?: return@withContext null
        runCatching {
            val docs = JSONObject(text).getJSONObject("response").getJSONArray("docs")
            (0 until docs.length()).map { docs.getJSONObject(it) }.map { d ->
                // title and creator are sometimes arrays
                fun field(k: String) = d.optJSONArray(k)?.optString(0) ?: d.optString(k)
                ArchiveItem(d.getString("identifier"), field("title").ifEmpty { d.getString("identifier") }, field("creator"), d.optInt("downloads"))
            }
        }.getOrNull()
    }
}

// ---------- the tab ----------

private val RELAX_SHELVES = listOf("Meditation", "Noise", "Sleep sounds", "Find")
/** Radio Browser answers fetched this run. */
private val relaxCache = mutableMapOf<String, List<Station>>()

private fun soma(id: String, title: String, about: String) = Station("radio:soma:$id", title, "https://ice2.somafm.com/$id-128-mp3",
    "https://somafm.com/img3/$id-400.jpg", "ambient", about, quality = "MP3 128k")

/** SomaFM's calmer channels are always there; Radio Browser's tagged stations are added when it answers. */
private val CALM = mapOf(
    "Meditation" to listOf(
        soma("dronezone", "Drone Zone", "Atmospheric textures for deep focus and meditation."),
        soma("deepspaceone", "Deep Space One", "Deep ambient electronic, experimental and space music."),
        soma("spacestation", "Space Station Soma", "Spaced-out ambient and mid-tempo electronica."),
    ),
    "Sleep sounds" to listOf(
        soma("sleepbot", "Sleepbot Environmental Station", "Calm ambient soundscapes for sleep."),
    ),
)
private val RELAX_TAGS = mapOf("Meditation" to listOf("meditation"), "Sleep sounds" to listOf("sleep", "rain", "nature sounds", "ocean"))

@Composable
fun RelaxScreen(radio: Radio, current: String?, playing: Boolean, listState: LazyListState, stopOthers: () -> Unit, play: (Station) -> Unit) {
    val ctx = LocalContext.current
    val focus = LocalFocusManager.current
    val favs by radio.favorites.collectAsStateWithLifecycle()
    var shelf by rememberSaveable { mutableStateOf("Meditation") }
    var query by rememberSaveable { mutableStateOf("") }
    val q = query.trim()
    var stations by remember { mutableStateOf<List<Station>>(emptyList()) }
    var found by remember { mutableStateOf<List<ArchiveItem>?>(null) }
    var loading by remember { mutableStateOf(false) }
    var failed by remember { mutableStateOf(false) }

    LaunchedEffect(shelf, if (shelf == "Find") q else "") {
        failed = false
        when (shelf) {
            "Find" -> {
                found = null
                if (q.length >= 2) {
                    delay(500)   // waits for typing to pause
                    loading = true
                    found = Archive.search(q)
                    failed = found == null
                }
            }
            "Noise" -> {}
            else -> {
                val cached = relaxCache[shelf]
                if (cached != null) stations = cached else {
                    val calm = CALM[shelf].orEmpty()
                    stations = calm
                    loading = true
                    val more = RELAX_TAGS[shelf].orEmpty().flatMap { radio.genre(it).orEmpty().take(20) }
                    stations = (calm + more).distinctBy { it.id }
                    if (more.isNotEmpty()) relaxCache[shelf] = stations
                }
            }
        }
        loading = false
    }

    Column(Modifier.fillMaxSize()) {
        Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 12.dp, vertical = 4.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            RELAX_SHELVES.forEach { c -> FilterChip(shelf == c, { shelf = c }, { Text(c) }) }
        }
        if (loading) LinearProgressIndicator(Modifier.fillMaxWidth())
        when (shelf) {
            "Noise" -> NoiseControls(stopOthers)
            "Find" -> FindList(ctx, query, { query = it }, focus, found, loading, failed, q, listState)
            else -> LazyColumn(Modifier.fillMaxSize(), state = listState) {
                item {
                    RelaxHint(if (shelf == "Meditation") "Ambient channels and meditation streams."
                        else "Ambient channels plus rain, ocean and nature streams.")
                }
                items(stations, key = { it.id }) { st ->
                    StationRow(st, st.id == current, st.id == current && playing, favs.any { it.id == st.id }, { Noise.stop(); play(st) }) { radio.toggleFavorite(st) }
                }
            }
        }
    }
}

@Composable
private fun RelaxHint(text: String) = Text(text, Modifier.padding(16.dp, 8.dp), style = MaterialTheme.typography.bodySmall,
    color = MaterialTheme.colorScheme.onSurfaceVariant)

private val TIMERS = listOf(0 to "No timer", 15 to "15 min", 30 to "30 min", 60 to "1 hour", 120 to "2 hours", 480 to "8 hours")

@Composable
private fun NoiseControls(stopOthers: () -> Unit) {
    val on by Noise.playing.collectAsStateWithLifecycle()
    val left by Noise.left.collectAsStateWithLifecycle()
    var kind by rememberSaveable { mutableStateOf(NoiseKind.Pink) }
    var softness by rememberSaveable { mutableFloatStateOf(0.4f) }
    var volume by rememberSaveable { mutableFloatStateOf(0.5f) }
    var minutes by rememberSaveable { mutableIntStateOf(60) }
    Column(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Noise made on your phone. No data used.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            NoiseKind.entries.forEach { k ->
                FilterChip(kind == k, { kind = k; if (on != null) Noise.start(k, softness, volume, minutes) }, { Text(k.label) })
            }
        }
        Text(kind.about, style = MaterialTheme.typography.bodyMedium)
        Text("Softness", style = MaterialTheme.typography.labelLarge)
        Slider(softness, { softness = it; Noise.setSoftness(it) })
        Text("Volume", style = MaterialTheme.typography.labelLarge)
        Slider(volume, { volume = it; Noise.setVolume(it) })
        Text("Timer", style = MaterialTheme.typography.labelLarge)
        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TIMERS.forEach { (m, label) -> FilterChip(minutes == m, { minutes = m }, { Text(label) }) }
        }
        Button(onClick = { if (on != null) Noise.stop() else { stopOthers(); Noise.start(kind, softness, volume, minutes) } }, Modifier.fillMaxWidth()) {
            Text(if (on != null) "Stop" + (if (left > 0) " (${left / 60}:%02d left)".format(left % 60) else "") else "Play ${kind.label.lowercase()} noise")
        }
    }
}

@Composable
private fun FindList(ctx: Context, query: String, set: (String) -> Unit, focus: FocusManager, found: List<ArchiveItem>?, loading: Boolean, failed: Boolean,
                     q: String, listState: LazyListState) {
    fun open(url: String) = runCatching { ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
    Column(Modifier.fillMaxSize()) {
        OutlinedTextField(query, set, Modifier.fillMaxWidth().padding(16.dp, 4.dp), placeholder = { Text("Find meditation, sleep, rain…") },
            singleLine = true, shape = RoundedCornerShape(28.dp), leadingIcon = { Icon(Icons.Filled.Search, null) },
            trailingIcon = if (query.isEmpty()) null else ({ IconButton(onClick = { set("") }) { Icon(Icons.Filled.Close, "Clear") } }),
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search), keyboardActions = KeyboardActions(onSearch = { focus.clearFocus() }))
        LazyColumn(Modifier.fillMaxSize(), state = listState) {
            item { RelaxHint("Searches free audio on the Internet Archive. Torrent opens the .torrent in your torrent app.") }
            if (failed) item { RelaxHint("Couldn't reach the Internet Archive. Try again in a moment.") }
            if (!loading && !failed && q.length >= 2 && found?.isEmpty() == true) item { RelaxHint("Nothing found for “$q”.") }
            items(found.orEmpty(), key = { it.id }) { item ->
                Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp)) {
                    Text(item.title, style = MaterialTheme.typography.bodyLarge, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    Text(listOf(item.by, "${item.downloads} downloads").filter { it.isNotEmpty() }.joinToString(" · "),
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                        TextButton(onClick = { open(item.page) }) { Text("Open") }
                        TextButton(onClick = { open(item.torrent) }) { Text("Torrent") }
                    }
                }
            }
        }
    }
}
