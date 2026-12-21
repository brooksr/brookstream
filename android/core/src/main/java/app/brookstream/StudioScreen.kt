package app.brookstream

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.media3.common.MediaItem
import coil3.compose.AsyncImage
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONObject

private fun JSONObject.items(key: String) = optJSONArray(key)?.let { a ->
    List(a.length()) { a.getJSONObject(it) }
}.orEmpty()

private fun JSONObject.names(key: String) = getJSONArray(key).let { a -> List(a.length()) { a.getString(it) } }

@Composable
private fun StudioCover(client: StudioClient, show: JSONObject) {
    val cover = show.optString("cover")
    val file by produceState<java.io.File?>(null, cover) {
        value = if (cover.isEmpty()) null else runCatching { client.asset(cover) }.getOrNull()
    }
    Surface(Modifier.size(84.dp), shape = RoundedCornerShape(16.dp), color = MaterialTheme.colorScheme.tertiaryContainer) {
        if (file != null) AsyncImage(file, "Show artwork", Modifier.fillMaxSize())
        else Box(contentAlignment = Alignment.Center) {
            Text(show.optString("title").take(1), style = MaterialTheme.typography.headlineLarge)
        }
    }
}

@Composable
private fun Picker(label: String, selected: String, options: List<String>, select: (String) -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    Box {
        OutlinedButton(onClick = { expanded = true }) { Text("$label · $selected ▾") }
        DropdownMenu(expanded, onDismissRequest = { expanded = false }) {
            options.forEach { option ->
                DropdownMenuItem(text = { Text(option) }, onClick = { select(option); expanded = false })
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun StudioScreen(client: StudioClient, close: () -> Unit, initial: String = "", play: (MediaItem) -> Unit) {
    var library by remember { mutableStateOf<JSONObject?>(null) }
    var selected by rememberSaveable { mutableStateOf(initial) }
    var editing by rememberSaveable { mutableStateOf("") }
    var fields by rememberSaveable { mutableStateOf("{}") }
    var message by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var reload by remember { mutableIntStateOf(0) }
    val scope = rememberCoroutineScope()
    val links = LocalUriHandler.current
    val shows = library?.items("shows").orEmpty()
    val show = shows.find { it.getString("id") == selected }
    val editingShow = editing == "show"
    fun back() {
        when {
            editing.isNotEmpty() -> { editing = ""; fields = "{}" }
            // Opened from the Shows page: Back returns there.
            selected.isNotEmpty() -> if (selected == initial) close() else selected = ""
            else -> close()
        }
        message = ""
    }
    BackHandler { back() }
    fun action(block: suspend () -> Unit) {
        if (busy) return
        busy = true
        message = ""
        scope.launch {
            try { block() } catch (e: Exception) { message = e.message ?: "Please retry." }
            finally { busy = false }
        }
    }
    fun edit(kind: String, value: JSONObject = JSONObject()) {
        val copy = JSONObject(value.toString())
        value.optJSONObject("draft")?.let { draft ->
            for (key in draft.keys()) copy.put(key,draft.get(key))
        }
        copy.remove("draft")
        copy.remove("episodes")
        copy.remove("sources")
        fields = copy.toString()
        editing = kind
    }
    LaunchedEffect(reload) {
        do {
            try { library = client.request("library") }
            catch (e: Exception) { message = e.message ?: "Studio unavailable"; break }
            val working = library!!.items("shows").any { s -> s.optBoolean("busy") || s.items("episodes").any { it.optBoolean("busy") } }
            if (!working) break
            delay(4000)
        } while (true)
    }
    Scaffold(modifier = Modifier.fillMaxSize(), topBar = {
        TopAppBar(title = { Text(when (editing) {
            "show" -> if (selected.isEmpty()) "Create podcast" else "Edit podcast"
            "episode" -> if (JSONObject(fields).has("id")) "Edit episode" else "Add episode"
            else -> "Podcast Studio"
        }) }, navigationIcon = { IconButton(onClick = { back() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") } },
            actions = { if (editing.isEmpty()) TextButton(onClick = { message = ""; reload++ }) { Text("Refresh") } })
    }) { pad ->
        key(selected, editing) {
            Column(Modifier.padding(pad).fillMaxSize().imePadding().verticalScroll(rememberScrollState()).padding(18.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                if (busy || library == null && message.isEmpty()) LinearProgressIndicator(Modifier.fillMaxWidth())
                if (message.isNotEmpty()) Text(message, color = MaterialTheme.colorScheme.error)
                val catalog = library ?: return@Column
                if (editing.isNotEmpty()) {
                    val form = JSONObject(fields)
                    val voices = catalog.names("voices")
                    val models = catalog.names("models")
                    fun set(k: String, v: Any) { fields = JSONObject(fields).put(k,v).toString() }
                    @Composable fun field(k: String, label: String, lines: Int = 1) {
                        OutlinedTextField(form.optString(k), { set(k,it) }, label = { Text(label) },
                            modifier = Modifier.fillMaxWidth(), minLines = lines, enabled = !busy, singleLine = lines == 1)
                    }
                    if (editingShow) {
                        Picker("Profile", form.optString("profile","Meditation"), catalog.names("profiles")) {
                            set("profile", it)
                            set("bed", if (it in listOf("Sleep","Meditation")) "Dusk" else "Off")
                        }
                    }
                    field("title", "Title")
                    field("description", "Description", 2)
                    Row {
                        for ((k,label) in listOf("title" to "Suggest title","description" to "Polish description")) {
                            TextButton(enabled = !busy, onClick = { action {
                                val query = JSONObject(fields).put("field",k)
                                if (!editingShow && show != null) query.put("model",show.getString("model")).put("profile",show.getString("profile"))
                                set(k,client.request("suggest",query).getString("value"))
                            } }) { Text(label) }
                        }
                    }
                    if (editingShow) {
                        field("direction","Recurring instructions",3)
                        if (form.optString("profile") == "Book Club") {
                            Toggle("Include published reviews",
                                "Search the web using the book title. Reviews may contain spoilers. Private passages stay on your server.",
                                form.optBoolean("reviews")) { set("reviews",it) }
                        }
                        Picker("Writer",form.optString("model",models.first()),models) { set("model",it) }
                        Picker("Speakers",form.optString("speakers","1"),listOf("1","2")) { set("speakers",it.toInt()) }
                        Picker("Voice",form.optString("voice",voices.first()),voices) { set("voice",it) }
                        if (form.optInt("speakers",1)==2) {
                            Picker("Co-host",form.optString("second",voices[1]),voices) { set("second",it) }
                        }
                        Picker("Music",form.optString("bed","Dusk"),catalog.names("beds")) { set("bed",it) }
                        Picker("Target minutes",form.optString("minutes","3"),listOf("1","2","3","5","10","15","20","30")) { set("minutes",it.toInt()) }
                        Picker("Schedule",form.optString("schedule","Manual"),catalog.names("schedules")) { set("schedule",it) }
                        Text("Schedules use server time. Covers and audio stay in your private library.",style=MaterialTheme.typography.bodySmall)
                    } else {
                        field("outline","Outline or notes",3)
                        field("script","Script",6)
                        Picker("Writing",form.optString("mode","Expand"),listOf("Expand","Verbatim")) { set("mode",it) }
                        Text("Expand uses any starting point. Verbatim reads your script as written. For two speakers use A: and B: on separate lines.",style=MaterialTheme.typography.bodySmall)
                    }
                    Button(enabled = !busy, onClick = { action {
                        val body = JSONObject(fields).put("action",editing).put("showId",selected)
                        if (editingShow) {
                            if (body.optInt("speakers",1)==2 && body.optString("voice",voices.first())==body.optString("second",voices[1])) {
                                message = "Choose different voices for your two speakers."
                                return@action
                            }
                            if (!body.has("second")) body.put("second",voices[1])
                            if (!body.has("bed")) body.put("bed","Dusk")
                            if (!body.has("minutes")) body.put("minutes",3)
                        } else if (body.optString("mode")=="Verbatim" && body.optString("script").isBlank()) {
                            message = "Enter a script or choose Expand."
                            return@action
                        }
                        val id = client.request("save",body).getString("id")
                        if (editingShow) selected = id
                        editing = ""
                        fields = "{}"
                        reload++
                    } }) { Text(if (editingShow) "Save podcast" else "Generate episode") }
                } else if (show == null) {
                    Text("Your private shows", style = MaterialTheme.typography.headlineSmall)
                    Text("Episodes appear here as soon as they’re ready.", style = MaterialTheme.typography.bodyMedium)
                    Button(onClick = { edit("show") }) { Text("Create podcast") }
                    shows.forEach { s ->
                        ElevatedCard(onClick = { selected = s.getString("id") }, modifier = Modifier.fillMaxWidth()) {
                            Row(Modifier.padding(14.dp),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(14.dp)) {
                                StudioCover(client,s)
                                Column {
                                    Text(s.getString("title"),style=MaterialTheme.typography.titleMedium,fontWeight=FontWeight.Bold)
                                    Text(s.getString("profile")+" · "+s.getString("schedule"),style=MaterialTheme.typography.bodySmall)
                                    Text("Episodes · "+s.items("episodes").size,style=MaterialTheme.typography.labelMedium)
                                }
                            }
                        }
                    }
                } else {
                    Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(14.dp)) {
                        StudioCover(client,show)
                        Column {
                            Text(show.getString("title"),style=MaterialTheme.typography.headlineSmall)
                            Text(show.getString("profile")+" · "+show.getString("schedule"),style=MaterialTheme.typography.labelLarge)
                        }
                    }
                    Text(show.optString("description"))
                    Text(listOfNotNull(show.getString("model"), show.getString("voice"),
                        show.getString("second").takeIf { show.getInt("speakers")==2 }).joinToString("  /  "),style=MaterialTheme.typography.bodySmall)
                    Row {
                        TextButton(onClick = { edit("show",show) }) { Text("Edit show") }
                        TextButton(enabled = !show.optBoolean("busy") && !busy, onClick = { action {
                            client.request("save",JSONObject().put("action","cover").put("showId",selected))
                            reload++
                        } }) { Text(if (show.optBoolean("busy")) "Making cover…" else "Generate cover") }
                    }
                    if (show.optString("error").isNotBlank()) Text(show.getString("error"),color=MaterialTheme.colorScheme.error)
                    Button(onClick = { edit("episode") }) { Text("Add episode") }
                    if (show.optString("profile")=="Book Club") {
                        Text("Weekly episodes use sampled passages from the past seven days. No new listening means no episode.",style=MaterialTheme.typography.bodySmall)
                        client.bookClub?.let { club ->
                            val enabled by club.enabled.collectAsState()
                            Toggle("Share audiobook passages", "Send played ranges and available text to your private Studio. Requires Record listening in Settings.",enabled,club::enable)
                        }
                    }
                    show.items("episodes").forEach { ep ->
                        var details by rememberSaveable(ep.getString("id")) { mutableStateOf(false) }
                        HorizontalDivider()
                        Text(ep.optString("title").ifBlank { "New episode" },style=MaterialTheme.typography.titleLarge)
                        if (ep.optBoolean("busy")) Text("Writing and recording…")
                        if (ep.optString("error").isNotEmpty()) Text(ep.getString("error"),color=MaterialTheme.colorScheme.error)
                        Text(ep.optString("description"))
                        Row(verticalAlignment=Alignment.CenterVertically) {
                            if (ep.has("audio")) FilledTonalButton(enabled=!busy,onClick={ action { play(client.media(show,ep)) } }) {
                                Text("Play · "+clock(ep.getLong("seconds")*1000))
                            }
                            TextButton(enabled=!ep.optBoolean("busy"),onClick={edit("episode",ep)}) { Text("Edit") }
                            TextButton(onClick={details=!details}) { Text(if (details) "Hide" else "Script") }
                        }
                        if (details) {
                            Text(ep.optString("script"))
                            ep.items("sources").forEach { source ->
                                val url=source.optString("url")
                                if (url.startsWith("https://")) Text(source.getString("outlet")+" · "+source.getString("title"),
                                    Modifier.clickable { runCatching { links.openUri(url) } },color=MaterialTheme.colorScheme.primary)
                            }
                        }
                    }
                }
            }
        }
    }
}
