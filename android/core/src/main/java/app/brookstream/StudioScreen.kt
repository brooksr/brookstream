package app.brookstream

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import coil3.compose.AsyncImage
import kotlinx.coroutines.launch
import org.json.JSONObject

private fun JSONObject.items(key: String) = optJSONArray(key)?.let { a ->
    List(a.length()) { a.getJSONObject(it) }
}.orEmpty()

private fun JSONObject.names(key: String) = getJSONArray(key).let { a -> List(a.length()) { a.getString(it) } }

/** What the Studio screen opens on: its list, or a form for one show or episode. */
data class StudioTarget(val showId: String = "", val edit: String = "", val episodeId: String? = null)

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

/**
 * On a Studio show's ordinary page: edit the show, add an episode or make a cover, and what is being written,
 * recorded or failed (finished episodes are in the page's own list).
 */
@Composable
internal fun StudioBar(client: StudioClient, repo: Repo, showId: String, edit: (StudioTarget) -> Unit) {
    val library by client.libraryFlow.collectAsState()
    val show = library?.items("shows")?.firstOrNull { it.getString("id") == showId } ?: return
    val scope = rememberCoroutineScope()
    var message by remember { mutableStateOf("") }
    Column(Modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        if (show.optString("description").isNotEmpty()) Text(show.optString("description"), style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(listOfNotNull(show.optString("model"), show.optString("voice"), show.optString("second").takeIf { show.optInt("speakers") == 2 },
            show.optString("schedule")).joinToString(" · "), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilledTonalButton(onClick = { edit(StudioTarget(showId, "episode")) }) { Text("Add episode") }
            OutlinedButton(onClick = { edit(StudioTarget(showId, "show")) }) { Text("Edit show") }
            TextButton(enabled = !show.optBoolean("busy"), onClick = {
                scope.launch {
                    message = runCatching { client.request("save", JSONObject().put("action", "cover").put("showId", showId)); client.refreshSoon(); "" }
                        .getOrElse { it.message ?: "Please retry." }
                }
            }) { Text(if (show.optBoolean("busy")) "Making cover…" else "New cover") }
        }
        if (show.optString("profile") == "Book Club") client.bookClub?.let { club ->
            val enabled by club.enabled.collectAsState()
            Toggle("Share audiobook passages", "Send played ranges and available text to your private Studio. Weekly episodes use the past " +
                "seven days; no new listening means no episode. Requires Record listening in Settings.", enabled, club::enable)
            if (enabled) TextButton(onClick = {
                scope.launch {
                    val n = club.sendRecent(repo)
                    message = if (n == 0) "No audiobook listening from the past week to send." else "Sent $n stretch${if (n == 1) "" else "es"} of listening."
                }
            }) { Text("Send this week's listening") }
        }
        if (show.optString("error").isNotBlank()) Text(show.getString("error"), color = MaterialTheme.colorScheme.error)
        if (message.isNotEmpty()) Text(message, style = MaterialTheme.typography.bodySmall)
        show.items("episodes").filter { it.optBoolean("busy") || it.optString("error").isNotBlank() || !it.has("audio") }.forEach { ep ->
            ElevatedCard(Modifier.fillMaxWidth().padding(top = 6.dp)) {
                Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(ep.optString("title").ifBlank { "New episode" }, style = MaterialTheme.typography.titleSmall)
                        if (ep.optBoolean("busy")) {
                            Text(if (ep.has("audio")) "Re-recording…" else "Writing and recording…", style = MaterialTheme.typography.bodySmall)
                            LinearProgressIndicator(Modifier.fillMaxWidth().padding(top = 6.dp))
                        } else Text(ep.optString("error"), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error)
                    }
                    if (!ep.optBoolean("busy")) TextButton(onClick = { edit(StudioTarget(showId, "episode", ep.getString("id"))) }) { Text("Edit") }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun StudioScreen(client: StudioClient, target: StudioTarget, close: () -> Unit, openShow: (String) -> Unit) {
    var library by remember { mutableStateOf(client.library) }
    var editing by remember { mutableStateOf("") }
    var fields by remember { mutableStateOf("{}") }
    var message by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val shows = library?.items("shows").orEmpty()
    val selected = target.showId
    BackHandler { close() }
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
            for (key in draft.keys()) copy.put(key, draft.get(key))
        }
        for (k in listOf("draft", "episodes", "sources", "chapters")) copy.remove(k)
        fields = copy.toString()
        editing = kind
    }
    LaunchedEffect(Unit) {
        runCatching { client.request("library") }.onSuccess { library = it }.onFailure { message = it.message ?: "Studio unavailable" }
        when (target.edit) {
            "show" -> edit("show", client.item(selected) ?: JSONObject())
            "episode" -> edit("episode", target.episodeId?.let { client.item(selected, it) } ?: JSONObject())
            "new" -> edit("show")
        }
    }
    Scaffold(modifier = Modifier.fillMaxSize(), topBar = {
        TopAppBar(title = { Text(when (editing) {
            "show" -> if (selected.isEmpty()) "Create podcast" else "Edit podcast"
            "episode" -> if (JSONObject(fields).has("id")) "Edit episode" else "Add episode"
            else -> "Podcast Studio"
        }) }, navigationIcon = { IconButton(onClick = close) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") } })
    }) { pad ->
        Column(Modifier.padding(pad).fillMaxSize().imePadding().verticalScroll(rememberScrollState()).padding(18.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)) {
            if (busy || library == null && message.isEmpty()) LinearProgressIndicator(Modifier.fillMaxWidth())
            if (message.isNotEmpty()) Text(message, color = MaterialTheme.colorScheme.error)
            val catalog = library ?: return@Column
            val show = shows.find { it.getString("id") == selected }
            if (editing.isNotEmpty()) {
                val form = JSONObject(fields)
                val editingShow = editing == "show"
                val voices = catalog.names("voices")
                val models = catalog.names("models")
                fun set(k: String, v: Any) { fields = JSONObject(fields).put(k, v).toString() }
                @Composable fun field(k: String, label: String, lines: Int = 1) {
                    OutlinedTextField(form.optString(k), { set(k, it) }, label = { Text(label) },
                        modifier = Modifier.fillMaxWidth(), minLines = lines, enabled = !busy, singleLine = lines == 1)
                }
                if (editingShow) {
                    Picker("Profile", form.optString("profile", "Meditation"), catalog.names("profiles")) {
                        set("profile", it)
                        set("bed", if (it in listOf("Sleep", "Meditation")) "Dusk" else "Off")
                    }
                }
                field("title", "Title")
                field("description", "Description", 2)
                Row {
                    for ((k, label) in listOf("title" to "Suggest title", "description" to "Polish description")) {
                        TextButton(enabled = !busy, onClick = { action {
                            val query = JSONObject(fields).put("field", k)
                            if (!editingShow && show != null) query.put("model", show.getString("model")).put("profile", show.getString("profile"))
                            set(k, client.request("suggest", query).getString("value"))
                        } }) { Text(label) }
                    }
                }
                if (editingShow) {
                    field("direction", "Recurring instructions", 3)
                    if (form.optString("profile") == "Book Club") {
                        Toggle("Include published reviews",
                            "Search the web using the book title. Reviews may contain spoilers. Private passages stay on your server.",
                            form.optBoolean("reviews")) { set("reviews", it) }
                    }
                    Picker("Writer", form.optString("model", models.first()), models) { set("model", it) }
                    Picker("Speakers", form.optString("speakers", "1"), listOf("1", "2")) { set("speakers", it.toInt()) }
                    Picker("Voice", form.optString("voice", voices.first()), voices) { set("voice", it) }
                    if (form.optInt("speakers", 1) == 2) {
                        Picker("Co-host", form.optString("second", voices[1]), voices) { set("second", it) }
                    }
                    Picker("Music", form.optString("bed", "Dusk"), catalog.names("beds")) { set("bed", it) }
                    Picker("Target minutes", form.optString("minutes", "3"), listOf("1", "2", "3", "5", "10", "15", "20", "30")) { set("minutes", it.toInt()) }
                    Picker("Schedule", form.optString("schedule", "Manual"), catalog.names("schedules")) { set("schedule", it) }
                    Text("Schedules use server time. Covers and audio stay in your private library.", style = MaterialTheme.typography.bodySmall)
                } else {
                    field("outline", "Outline or notes", 3)
                    field("script", "Script", 6)
                    Picker("Writing", form.optString("mode", "Expand"), listOf("Expand", "Verbatim")) { set("mode", it) }
                    Text("Expand writes from any starting point (news and book club episodes bring their own material). Verbatim reads " +
                        "your script as written. For two speakers use A: and B: on separate lines; a line starting ## is a chapter title.",
                        style = MaterialTheme.typography.bodySmall)
                }
                Button(enabled = !busy, onClick = { action {
                    val body = JSONObject(fields).put("action", editing).put("showId", selected)
                    if (editingShow) {
                        if (body.optInt("speakers", 1) == 2 && body.optString("voice", voices.first()) == body.optString("second", voices[1])) {
                            message = "Choose different voices for your two speakers."
                            return@action
                        }
                        if (!body.has("second")) body.put("second", voices[1])
                        if (!body.has("bed")) body.put("bed", "Dusk")
                        if (!body.has("minutes")) body.put("minutes", 3)
                    } else if (body.optString("mode") == "Verbatim" && body.optString("script").isBlank()) {
                        message = "Enter a script or choose Expand."
                        return@action
                    }
                    val id = client.request("save", body).getString("id")
                    client.refreshSoon()
                    if (editingShow && selected.isEmpty()) openShow(Repo.STUDIO + id) else close()
                } }) { Text(if (editingShow) "Save podcast" else "Generate episode") }
            } else {
                Text("Your private shows", style = MaterialTheme.typography.headlineSmall)
                Text("They're listed on the Shows page under My Podcast. New episodes appear there as soon as they're ready.",
                    style = MaterialTheme.typography.bodyMedium)
                Button(onClick = { edit("show") }) { Text("Create podcast") }
                shows.forEach { s ->
                    ElevatedCard(onClick = { openShow(Repo.STUDIO + s.getString("id")) }, modifier = Modifier.fillMaxWidth()) {
                        Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                            StudioCover(client, s)
                            Column {
                                Text(s.getString("title"), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                                Text(s.getString("profile") + " · " + s.getString("schedule"), style = MaterialTheme.typography.bodySmall)
                                Text("Episodes · " + s.items("episodes").count { it.has("audio") }, style = MaterialTheme.typography.labelMedium)
                            }
                        }
                    }
                }
            }
        }
    }
}
