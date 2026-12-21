package app.brookstream

import android.content.Context
import android.content.SharedPreferences
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.edit
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

/**
 * Brookstream's own settings, kept on the phone (the "player" preferences, beside the speed).
 * Compose state, so the theme and the player's buttons follow a change at once; the service
 * reads the playback ones as it goes.
 */
object Settings {
    private var prefs: SharedPreferences? = null

    /** A setting kept in the preferences under [key], as Compose state. */
    private class Pref<T>(private val key: String, private val default: T) {
        val state = mutableStateOf(default)
        @Suppress("UNCHECKED_CAST")
        fun load(p: SharedPreferences) {
            state.value = when (default) {
                is Boolean -> p.getBoolean(key, default)
                is Int -> p.getInt(key, default)
                is String -> p.getString(key, default) ?: default
                else -> default
            } as T
        }
        fun set(v: T) {
            state.value = v
            prefs?.edit {
                when (v) { is Boolean -> putBoolean(key, v); is Int -> putInt(key, v); is String -> putString(key, v) }
            }
        }
    }
    private val listeningP = Pref("recordListening", true)
    var recordListening: Boolean
        get() = listeningP.state.value
        set(value) {
            ListeningStore.flush()
            ListeningStore.meter.reset()
            listeningP.set(value)
        }
    private val themeP = Pref("theme", "system")
    private val dynamicColorP = Pref("dynamicColor", true)
    private val startTabP = Pref("startTab", 0)
    private val skipBackP = Pref("skipBack", 10)
    private val skipForwardP = Pref("skipForward", 30)
    private val offlineCountP = Pref("offlineCount", 6)
    private val adFreeP = Pref("adFree", true)
    private val autoSkipP = Pref("autoSkipSponsors", true)
    private val skipSoundP = Pref("skipSound", true)
    private val autoRefreshP = Pref("autoRefresh", true)
    private val serverUrlP = Pref("serverUrl", "")
    private val serverTokenP = Pref("serverToken", "")      // sealed (Secrets)
    private val serverFeaturesP = Pref("serverFeatures", "")

    /** "system", "light" or "dark". */
    var theme: String get() = themeP.state.value; set(v) = themeP.set(v)
    /** The wallpaper's colours (Material You) rather than the standard ones. */
    var dynamicColor: Boolean get() = dynamicColorP.state.value; set(v) = dynamicColorP.set(v)
    /** The tab Brookstream opens on: 1 Shows, 4 Books, 5 Radio, 2 News, 6 Watch; 0 the last one used. */
    var startTab: Int get() = startTabP.state.value; set(v) = startTabP.set(v)
    var skipBackSec: Int get() = skipBackP.state.value; set(v) = skipBackP.set(v)
    var skipForwardSec: Int get() = skipForwardP.state.value; set(v) = skipForwardP.set(v)
    /** Play the server's ad-free copy of an episode when there is one. */
    var offlineCount: Int get() = offlineCountP.state.value; set(v) = offlineCountP.set(v)
    var adFree: Boolean get() = adFreeP.state.value; set(v) = adFreeP.set(v)
    /** Jump over the sponsor reads the second pass found, without asking. */
    var autoSkipSponsors: Boolean get() = autoSkipP.state.value; set(v) = autoSkipP.set(v)
    /** A record needle lifting and dropping, with a short fade, when a sponsor read is skipped by itself. */
    var skipSound: Boolean get() = skipSoundP.state.value; set(v) = skipSoundP.set(v)
    /** Check for new episodes every 15 minutes while the app is showing. */
    var autoRefresh: Boolean get() = autoRefreshP.state.value; set(v) = autoRefreshP.set(v)

    /** A Brookstream server's address, like http://192.0.2.10:8790; "" for none. */
    var serverUrl: String get() = serverUrlP.state.value; set(v) = serverUrlP.set(v.trim())
    /** What the server said it does, comma-separated (BrookstreamServer.ping). */
    var serverFeatures: String get() = serverFeaturesP.state.value; set(v) = serverFeaturesP.set(v)
    @Volatile private var tokenPlain: String? = null
    /** Its token, kept encrypted on the phone. */
    var serverToken: String
        get() = tokenPlain ?: Secrets.open(serverTokenP.state.value).also { tokenPlain = it }
        set(v) { tokenPlain = v.trim(); serverTokenP.set(Secrets.seal(v.trim())) }

    fun init(ctx: Context) {
        if (prefs != null) return
        val p = ctx.getSharedPreferences("player", 0).also { prefs = it }
        listOf(listeningP, themeP, dynamicColorP, startTabP, skipBackP, skipForwardP, offlineCountP, adFreeP, autoSkipP, autoRefreshP, serverUrlP, serverTokenP, serverFeaturesP).forEach { it.load(p) }
    }

    /** The tab to open on: the start tab, or the last one used. */
    fun firstTab(): Int = startTab.takeIf { it != 0 } ?: (prefs?.getInt("lastTab", 1) ?: 1)
    fun rememberTab(t: Int) { prefs?.edit { putInt("lastTab", t) } }

}

// ---------- the page ----------

private val START_TABS = listOf(0 to "Last used", 1 to "Shows", 4 to "Books", 5 to "Music", 2 to "News", 6 to "Watch")
private val SPEED_CHOICES = listOf(0.8f, 1f, 1.2f, 1.5f, 1.8f, 2f)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(repo: Repo, onClose: () -> Unit) {
    var stats by androidx.compose.runtime.saveable.rememberSaveable { mutableStateOf(false) }
    if (stats) {
        ListeningScreen { stats = false }
        return
    }
    BackHandler(onBack = onClose)
    val scope = rememberCoroutineScope()
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val prefs = remember { ctx.getSharedPreferences("player", 0) }
    var speed by remember { mutableFloatStateOf(prefs.getFloat("speed", 1f)) }
    val refreshing by repo.refreshing.collectAsState()
    val updated by repo.updated.collectAsState()

    Scaffold(topBar = {
        TopAppBar(title = { Text("Settings") }, navigationIcon = {
            IconButton(onClick = onClose) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Close settings") }
        })
    }) { pad ->
        Column(Modifier.padding(pad).fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = 32.dp)) {
            Section("Brookstream")
            TextButton(onClick = { stats = true }, modifier = Modifier.padding(horizontal = 8.dp)) {
                Text("Listening statistics")
            }
            Label("Theme")
            Choices(listOf("system" to "System", "light" to "Light", "dark" to "Dark"), Settings.theme, { Settings.theme = it })
            if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.S) Toggle("Wallpaper colours", "Material You colours from your wallpaper", Settings.dynamicColor, { Settings.dynamicColor = it })
            Label("Open on")
            Choices(START_TABS.filter { it.first != 6 || Addons.current.server?.hasWatch == true }, Settings.startTab, { Settings.startTab = it })

            Section("Playback")
            Label("Speed for new episodes")
            Choices(SPEED_CHOICES.map { it to (if (it == 1f) "1×" else "${it}×") }, speed) { speed = it; prefs.edit { putFloat("speed", it) } }
            Label("Skip back")
            Choices(listOf(5, 10, 30).map { it to "$it s" }, Settings.skipBackSec, { Settings.skipBackSec = it })
            Label("Skip forward")
            Choices(listOf(5, 10, 30).map { it to "$it s" }, Settings.skipForwardSec, { Settings.skipForwardSec = it })
            if (Addons.current.server?.makesAdFree == true) Toggle("Ad-free copies", "Play the server's copy with the ads cut, when there is one (at home)", Settings.adFree, { Settings.adFree = it })
            if (Addons.current.server?.makesAdFree == true) Toggle("Skip sponsor reads", "Jump over the host's ad reads the server found, without asking", Settings.autoSkipSponsors, { Settings.autoSkipSponsors = it })
            if (Addons.current.server?.makesAdFree == true && Settings.autoSkipSponsors) Toggle("Needle sound on skips", "A record needle lifts and drops, with a short fade, so a skip isn't a jolt", Settings.skipSound, { Settings.skipSound = it })

            if (Addons.current.server?.makesAdFree == true) {
                Section("On this phone")
                val saved by Offline.saved.collectAsState()
                val saving by Offline.status.collectAsState()
                Label("${saved.size} episodes · ${saved.values.sumOf { it.length() } / 1048576} of 600 MiB")
                Choices(listOf(0 to "Off", 3 to "3", 6 to "6", 10 to "10"), Settings.offlineCount) {
                    Settings.offlineCount = it
                    Offline.request(ctx)
                }
                Text("On unmetered networks, save home copies from Up next, unfinished episodes and recent shows. Completed and older copies rotate out. Off clears the cache on the next check.",
                    Modifier.padding(horizontal = 16.dp), style = MaterialTheme.typography.bodySmall)
                TextButton(onClick = { Offline.request(ctx) }, enabled = saving.isEmpty() || !saving.startsWith("Saving")) {
                    Text(saving.ifEmpty { "Check downloads" })
                }
            }
            OpmlSection(repo)
            if (Addons.current.serverSetup) ServerSection(repo)
            Section("Updates")
            Toggle("Check for new episodes", "Every 15 minutes while Brookstream is open", Settings.autoRefresh, { Settings.autoRefresh = it })
            Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Episode lists", style = MaterialTheme.typography.bodyLarge)
                    Text(if (updated > 0) "Checked " + android.text.format.DateUtils.getRelativeTimeSpanString(updated * 1000) else "Not checked yet",
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                FilledTonalButton(onClick = { scope.launch { repo.refresh(everything = true) } }, enabled = !refreshing) {
                    Text(if (refreshing) "Refreshing…" else "Refresh now")
                }
            }

            Addons.current.SettingsSections(repo)

            Section("About")
            Text("Brookstream ${BuildConfig.VERSION_NAME}" + Addons.current.buildNote,
                Modifier.padding(horizontal = 16.dp, vertical = 4.dp), style = MaterialTheme.typography.bodyMedium)
        }
    }
}

fun hour(h: Int) = when {
    h == 0 -> "12 AM"; h < 12 -> "$h AM"; h == 12 -> "12 PM"; else -> "${h - 12} PM"
}

@Composable
fun Section(title: String) {
    HorizontalDivider(Modifier.padding(top = 12.dp))
    Text(title, Modifier.padding(start = 16.dp, top = 16.dp, bottom = 4.dp), style = MaterialTheme.typography.titleSmall,
        color = MaterialTheme.colorScheme.primary, fontWeight = FontWeight.SemiBold)
}

@Composable
fun Label(text: String) {
    Text(text, Modifier.padding(start = 16.dp, top = 10.dp), style = MaterialTheme.typography.bodyLarge)
}

@Composable
fun <T> Choices(options: List<Pair<T, String>>, selected: T, onSelect: (T) -> Unit) {
    FlowRow(Modifier.padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        options.forEach { (v, label) -> FilterChip(selected == v, { onSelect(v) }, { Text(label) }) }
    }
}

@Composable
fun Toggle(title: String, detail: String?, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().clickable { onChange(!checked) }.padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyLarge)
            if (detail != null) Text(detail, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Spacer(Modifier.width(12.dp))
        Switch(checked, null)
    }
}

/** Settings → Server: a Brookstream server's address and token, with a check that both work. */
@Composable
private fun ServerSection(repo: Repo) {
    val scope = rememberCoroutineScope()
    var url by remember { mutableStateOf(Settings.serverUrl) }
    var token by remember { mutableStateOf(Settings.serverToken) }
    var note by remember { mutableStateOf(if (Settings.serverUrl.isEmpty()) "" else "Saved.") }
    var ok by remember { mutableStateOf(true) }
    var checking by remember { mutableStateOf(false) }
    Section("Server")
    Text("Optional. A Brookstream server keeps your shows and progress in step across devices and reads the feeds for you. " +
        "Run one with Docker (see the project's README), then enter its address.",
        Modifier.padding(horizontal = 16.dp), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    OutlinedTextField(url, { url = it }, Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp),
        label = { Text("Address") }, placeholder = { Text("http://192.168.1.20:8790") }, singleLine = true,
        keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(keyboardType = androidx.compose.ui.text.input.KeyboardType.Uri))
    OutlinedTextField(token, { token = it }, Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp),
        label = { Text("Token") }, singleLine = true,
        visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation())
    Row(Modifier.padding(horizontal = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        TextButton(enabled = !checking, onClick = {
            val u = url.trim().trimEnd('/')
            if (u.isNotEmpty() && !u.startsWith("http://") && !u.startsWith("https://")) { ok = false; note = "The address starts with http:// or https://."; return@TextButton }
            checking = true
            scope.launch {
                val r: Result<Pair<String, Set<String>>> = if (u.isEmpty()) Result.success("" to emptySet()) else
                    kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) { runCatching { BrookstreamServer(u, token.trim()).ping() } }
                checking = false
                r.fold({ (version, features) ->
                    Settings.serverUrl = u; Settings.serverToken = token; Settings.serverFeatures = features.sorted().joinToString(",")
                    ok = true
                    val extras = listOfNotNull("ad-free copies".takeIf { "adfree" in features }, "your media".takeIf { "media" in features },
                        "the Watch list".takeIf { "watch" in features })
                    note = if (u.isEmpty()) "No server: shows and progress stay on this phone." else "Connected (server $version). Your shows are sent to it." +
                        (if (extras.isEmpty()) "" else " It also has " + extras.joinToString(", ") + ".")
                    if (u.isNotEmpty()) { repo.pushSubscriptions(); repo.refresh(everything = false) }
                }, { e -> ok = false; note = "Couldn't connect: ${e.message ?: e.javaClass.simpleName}" })
            }
        }) { Text(if (checking) "Checking…" else "Save and check") }
        if (Settings.serverUrl.isNotEmpty()) TextButton(onClick = {
            url = ""; token = ""; Settings.serverUrl = ""; Settings.serverToken = ""; Settings.serverFeatures = ""; ok = true; note = "No server: shows and progress stay on this phone."
        }) { Text("Disconnect") }
    }
    if (note.isNotEmpty()) Text(note, Modifier.padding(horizontal = 16.dp), style = MaterialTheme.typography.bodySmall,
        color = if (ok) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.error)
}

/** Settings → Your shows: move subscriptions in from another podcast app, or out to one (OPML files). */
@Composable
private fun OpmlSection(repo: Repo) {
    val scope = rememberCoroutineScope()
    val ctx = androidx.compose.ui.platform.LocalContext.current
    var note by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    val importer = androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        busy = true; note = "Reading the file and each show's feed…"
        scope.launch {
            note = runCatching {
                val text = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                    ctx.contentResolver.openInputStream(uri)!!.use { it.readBytes().take(5_000_000).toByteArray().decodeToString() }
                }
                val (added, had) = repo.importOpml(text)
                "Added $added show${if (added == 1) "" else "s"}" + if (had > 0) " ($had already followed)." else "."
            }.getOrElse { "Couldn't import: ${it.message ?: it.javaClass.simpleName}" }
            busy = false
        }
    }
    val exporter = androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.CreateDocument("text/x-opml")) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        scope.launch {
            note = runCatching {
                kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                    ctx.contentResolver.openOutputStream(uri)!!.use { it.write(repo.exportOpml().toByteArray()) }
                }
                "Saved."
            }.getOrElse { "Couldn't save: ${it.message ?: it.javaClass.simpleName}" }
        }
    }
    Section("Your shows")
    Text("Bring your subscriptions from another podcast app, or take them to one, as an OPML file.",
        Modifier.padding(horizontal = 16.dp), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    Row(Modifier.padding(horizontal = 8.dp)) {
        TextButton(enabled = !busy, onClick = { importer.launch(arrayOf("text/x-opml", "text/xml", "application/xml", "application/octet-stream", "text/plain", "*/*")) }) {
            Text("Import OPML")
        }
        TextButton(onClick = { exporter.launch("brookstream-shows.opml") }) { Text("Export OPML") }
    }
    if (note.isNotEmpty()) Text(note, Modifier.padding(horizontal = 16.dp), style = MaterialTheme.typography.bodySmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant)
}
