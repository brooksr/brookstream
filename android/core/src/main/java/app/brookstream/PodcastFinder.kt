package app.brookstream

import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch

/** Apple's podcast genres (IDs for its search and charts). */
private val GENRES = listOf(0 to "Any genre", 1301 to "Arts", 1321 to "Business", 1303 to "Comedy", 1304 to "Education", 1483 to "Fiction",
    1511 to "Government", 1512 to "Health & Fitness", 1487 to "History", 1305 to "Kids & Family", 1502 to "Leisure", 1310 to "Music",
    1489 to "News", 1314 to "Religion & Spirituality", 1533 to "Science", 1324 to "Society & Culture", 1545 to "Sports",
    1318 to "Technology", 1488 to "True Crime", 1309 to "TV & Film")
private val COUNTRIES = listOf("US" to "United States", "GB" to "United Kingdom", "CA" to "Canada", "AU" to "Australia", "IE" to "Ireland",
    "NZ" to "New Zealand", "IN" to "India", "DE" to "Germany", "FR" to "France", "ES" to "Spain", "MX" to "Mexico", "JP" to "Japan")
private val MATCH = listOf<Pair<String?, String>>(null to "Match anything", "titleTerm" to "Show name", "authorTerm" to "Host / author",
    "descriptionTerm" to "Description")
private val ACTIVE = listOf(0 to "Any time", 7 to "New in a week", 30 to "New in a month", 90 to "New in 3 months", 365 to "New in a year")
private val MIN_EPS = listOf(0 to "Any length", 10 to "10+ episodes", 50 to "50+ episodes", 200 to "200+ episodes", 500 to "500+ episodes")
private val SORTS = listOf("relevance" to "Best match", "newest" to "Newest episode", "episodes" to "Most episodes", "name" to "Name")

/**
 * Find podcasts in Apple's directory: shows or single episodes, by name, host or description, with genre,
 * country, how recently it published, how many episodes, explicit and already-subscribed filters, and sorting.
 * An empty search with a genre (or none) shows that chart's top 100.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PodcastFinderSheet(repo: Repo, shows: List<Show>, onDismiss: () -> Unit, open: (Show) -> Unit) {
    val scope = rememberCoroutineScope()
    var query by rememberSaveable { mutableStateOf("") }
    var episodesMode by rememberSaveable { mutableStateOf(false) }
    var match by rememberSaveable { mutableStateOf<String?>(null) }
    var genre by rememberSaveable { mutableStateOf(0) }
    var country by rememberSaveable { mutableStateOf("US") }
    var active by rememberSaveable { mutableStateOf(0) }
    var minEps by rememberSaveable { mutableStateOf(0) }
    var sort by rememberSaveable { mutableStateOf("relevance") }
    var hideExplicit by rememberSaveable { mutableStateOf(false) }
    var hideMine by rememberSaveable { mutableStateOf(false) }
    var found by remember { mutableStateOf<List<FoundShow>?>(null) }
    var foundEps by remember { mutableStateOf<List<FoundEpisode>?>(null) }
    var chart by remember { mutableStateOf(false) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var added by remember { mutableStateOf(setOf<String>()) }
    val mine = remember(shows) { shows.map { it.id }.toSet() }

    fun run() {
        loading = true; error = null
        scope.launch {
            val q = query.trim()
            if (episodesMode && q.length >= 2) {
                foundEps = repo.findEpisodes(q, genre, country); found = null; chart = false
                if (foundEps == null) error = "Couldn't reach Apple's directory."
            } else {
                chart = q.length < 2
                found = if (chart) repo.topShows(genre, country) else repo.findShows(q, match, genre, country); foundEps = null
                if (found == null) error = "Couldn't reach Apple's directory."
            }
            loading = false
        }
    }
    // Open on the chart; re-run when a server-side filter changes.
    LaunchedEffect(genre, country, episodesMode, match) { if (query.isBlank() || found != null || foundEps != null) run() }

    val now = System.currentTimeMillis() / 1000
    val showList = remember(found, active, minEps, sort, hideExplicit, hideMine, mine) {
        found.orEmpty().asSequence()
            .filter { active == 0 || it.show.newest > now - active * 86400L }
            .filter { it.episodes >= minEps }
            .filter { !hideExplicit || !it.explicit }
            .filter { !hideMine || it.show.id !in mine }
            .toList().let { l ->
                when (sort) {
                    "newest" -> l.sortedByDescending { it.show.newest }
                    "episodes" -> l.sortedByDescending { it.episodes }
                    "name" -> l.sortedBy { it.show.title.lowercase() }
                    else -> l
                }
            }
    }
    val epList = remember(foundEps, active, sort, hideMine, mine) {
        foundEps.orEmpty().filter { (active == 0 || it.date > now - active * 86400L) && (!hideMine || it.showId !in mine) }
            .let { l -> if (sort == "newest") l.sortedByDescending { it.date } else if (sort == "name") l.sortedBy { it.title.lowercase() } else l }
    }

    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
            Text("Find podcasts", style = MaterialTheme.typography.titleLarge)
            Text("Apple's podcast directory. Leave the search empty for the top 100 (pick a genre for its chart).",
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth().padding(top = 8.dp), singleLine = true,
                placeholder = { Text(if (episodesMode) "Episode topic, guest, title" else "Show, host, topic") },
                leadingIcon = { Icon(Icons.Filled.Search, null) },
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search), keyboardActions = KeyboardActions(onSearch = { run() }),
                trailingIcon = { if (loading) CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp) })
            SingleChoiceSegmentedButtonRow(Modifier.padding(top = 8.dp).fillMaxWidth()) {
                listOf(false to "Shows", true to "Episodes").forEachIndexed { i, (v, label) ->
                    SegmentedButton(episodesMode == v, { episodesMode = v }, SegmentedButtonDefaults.itemShape(i, 2), icon = {}) { Text(label) }
                }
            }
        }
        Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 12.dp, vertical = 4.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (!episodesMode) PickChip("Match anything", MATCH, match) { match = it }
            PickChip("Any genre", GENRES, genre) { genre = it }
            PickChip("United States", COUNTRIES, country) { country = it }
            PickChip("Any time", ACTIVE, active) { active = it }
            if (!episodesMode) PickChip("Any length", MIN_EPS, minEps) { minEps = it }
            PickChip("Best match", SORTS.filter { !episodesMode || it.first != "episodes" }, sort) { sort = it }
            if (!episodesMode) FilterChip(hideExplicit, { hideExplicit = !hideExplicit }, { Text("No explicit") })
            FilterChip(hideMine, { hideMine = !hideMine }, { Text("Not subscribed") })
        }
        error?.let { Text(it, Modifier.padding(horizontal = 16.dp), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall) }
        LazyColumn(Modifier.fillMaxWidth().heightIn(max = 620.dp), contentPadding = PaddingValues(bottom = 24.dp)) {
            if (found != null) {
                item {
                    Text(when {
                        showList.isEmpty() -> "Nothing matches these filters."
                        chart -> "Top ${showList.size} · ${GENRES.first { it.first == genre }.second.replace("Any genre", "all genres")}"
                        else -> "${showList.size} shows" + if (showList.size < found!!.size) " (of ${found!!.size})" else ""
                    }, Modifier.padding(16.dp, 8.dp), style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.primary)
                }
                items(showList, key = { "s" + it.show.id }) { f ->
                    val subscribed = f.show.id in mine || f.show.id in added
                    Row(Modifier.fillMaxWidth().clickable { repo.preview(f.show); open(f.show) }.padding(horizontal = 16.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        Art(f.show.art, Modifier.size(56.dp))
                        Column(Modifier.weight(1f).padding(horizontal = 12.dp)) {
                            Text(f.show.title, style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            Text(f.show.author, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1,
                                overflow = TextOverflow.Ellipsis)
                            Text(listOfNotNull(f.genre.takeIf { it.isNotEmpty() }, "${f.episodes} episodes".takeIf { f.episodes > 0 },
                                agoShort(f.show.newest).takeIf { it.isNotEmpty() }?.let { "latest $it" }, "Explicit".takeIf { f.explicit }).joinToString(" · "),
                                style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1)
                        }
                        FilledTonalIconButton(onClick = { added = added + f.show.id; scope.launch { repo.subscribe(f.show) } }, enabled = !subscribed) {
                            Icon(if (subscribed) Icons.Filled.Check else Icons.Filled.Add, if (subscribed) "Subscribed" else "Subscribe")
                        }
                    }
                }
            }
            if (foundEps != null) {
                item { Text(if (epList.isEmpty()) "No episodes match." else "${epList.size} episodes", Modifier.padding(16.dp, 8.dp),
                    style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.primary) }
                items(epList, key = { "e" + it.url + it.title }) { e ->
                    Row(Modifier.fillMaxWidth().clickable {
                        scope.launch { repo.appleShowById(e.showId)?.let { s -> repo.preview(s); open(s) } ?: run { error = "Couldn't open that show." } }
                    }.padding(horizontal = 16.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                        Art(e.art, Modifier.size(56.dp))
                        Column(Modifier.weight(1f).padding(start = 12.dp)) {
                            Text(e.title, style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            Text(listOfNotNull(e.showTitle, agoShort(e.date).takeIf { it.isNotEmpty() }, mins(e.secs).takeIf { e.secs > 0 }).joinToString(" · "),
                                style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        }
                    }
                }
            }
        }
    }
}
