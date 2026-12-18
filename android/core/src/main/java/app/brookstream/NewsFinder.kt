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
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.launch

private val LOCALES = listOf("en" to "English", "" to "Any language", "es" to "Spanish", "fr" to "French", "de" to "German", "it" to "Italian", "pt" to "Portuguese")
private val FOLLOWERS = listOf(0 to "Any following", 100 to "100+ followers", 1000 to "1K+ followers", 10_000 to "10K+ followers", 100_000 to "100K+ followers")
private val FRESH = listOf(0 to "Any time", 2 to "Posted in 2 days", 7 to "Posted this week", 30 to "Posted this month")
private val FEED_SORTS = listOf("followers" to "Most followed", "relevance" to "Best match", "busy" to "Most posts")
private const val MINE = "My feeds"

private fun k(n: Int) = if (n >= 1_000_000) "%.1fM".format(n / 1e6) else if (n >= 1000) "${n / 1000}K" else "$n"

/**
 * Find news feeds to add to the News tab: publishers and topics from Feedly's directory (with language, following,
 * freshness and sort), a Google News feed for any topic, or the feeds a website advertises. Added feeds stay on this phone.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun NewsFinderSheet(news: News, onDismiss: () -> Unit) {
    val scope = rememberCoroutineScope()
    val userFeeds by news.userFeeds.collectAsStateWithLifecycle()
    var mode by rememberSaveable { mutableStateOf("publishers") }
    var query by rememberSaveable { mutableStateOf("") }
    var locale by rememberSaveable { mutableStateOf("en") }
    var minFollowers by rememberSaveable { mutableStateOf(0) }
    var fresh by rememberSaveable { mutableStateOf(0) }
    var sort by rememberSaveable { mutableStateOf("followers") }
    val categories = remember(userFeeds) { (listOf(MINE) + news.feeds.map { it.category }).distinct() }
    var category by rememberSaveable { mutableStateOf(MINE) }
    var hits by remember { mutableStateOf<List<News.FeedHit>?>(null) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var previews by remember { mutableStateOf(mapOf<String, List<Article>?>()) }
    var adding by remember { mutableStateOf(setOf<String>()) }

    fun run() {
        val q = query.trim()
        if (q.length < 2) return
        loading = true; error = null
        scope.launch {
            hits = when (mode) {
                "topic" -> listOf(news.googleNews(q))
                "site" -> news.discover(q).also { if (it.isEmpty()) error = "No RSS or Atom feed found on $q." }
                else -> news.searchFeeds(q, locale).also { if (it == null) error = "Couldn't reach Feedly's directory." }
            }
            loading = false
        }
    }
    LaunchedEffect(mode, locale) { hits = null; if (query.isNotBlank()) run() }

    val now = System.currentTimeMillis() / 1000
    val shown = remember(hits, minFollowers, fresh, sort) {
        hits.orEmpty().filter { mode != "publishers" || ((it.followers >= minFollowers) && (fresh == 0 || it.updated > now - fresh * 86400L)) }
            .let { l -> if (mode != "publishers") l else when (sort) {
                "followers" -> l.sortedByDescending { it.followers }
                "busy" -> l.sortedByDescending { it.perWeek }
                else -> l
            } }
    }

    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
            Text("Find news feeds", style = MaterialTheme.typography.titleLarge)
            SingleChoiceSegmentedButtonRow(Modifier.padding(top = 8.dp).fillMaxWidth()) {
                listOf("publishers" to "Publishers", "topic" to "Topic", "site" to "Website").forEachIndexed { i, (v, label) ->
                    SegmentedButton(mode == v, { mode = v }, SegmentedButtonDefaults.itemShape(i, 3), icon = {}) { Text(label) }
                }
            }
            Text(when (mode) {
                "topic" -> "A Google News feed for any topic, phrase or person. Add “site:latimes.com” to keep to one outlet."
                "site" -> "A site's own feeds, e.g. theatlantic.com or a blog's address."
                else -> "Feedly's directory of publishers, blogs and sections, by name or topic."
            }, Modifier.padding(top = 4.dp), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth().padding(top = 8.dp), singleLine = true,
                placeholder = { Text(when (mode) { "topic" -> "e.g. local wildfire"; "site" -> "e.g. propublica.org"; else -> "e.g. climate, The Atlantic, F1" }) },
                leadingIcon = { Icon(Icons.Filled.Search, null) },
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search), keyboardActions = KeyboardActions(onSearch = { run() }),
                trailingIcon = { if (loading) CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp) })
        }
        Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 12.dp, vertical = 4.dp), horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically) {
            PickChip("Add to: $MINE", categories.map { it to "Add to: $it" }, category) { category = it }
            if (mode == "publishers") {
                PickChip("Most followed", FEED_SORTS, sort) { sort = it }
                PickChip("English", LOCALES, locale) { locale = it }
                PickChip("Any following", FOLLOWERS, minFollowers) { minFollowers = it }
                PickChip("Any time", FRESH, fresh) { fresh = it }
            }
        }
        error?.let { Text(it, Modifier.padding(horizontal = 16.dp), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall) }
        LazyColumn(Modifier.fillMaxWidth().heightIn(max = 620.dp), contentPadding = PaddingValues(bottom = 24.dp)) {
            if (hits != null) item { Header(if (shown.isEmpty()) "Nothing matches." else "${shown.size} feeds") }
            items(shown, key = { "h" + it.url }) { h ->
                val added = news.has(h.url) || h.url in adding
                val preview = previews[h.url]
                Column(Modifier.fillMaxWidth().clickable {
                    if (h.url in previews) previews = previews - h.url
                    else { previews = previews + (h.url to null); scope.launch { previews = previews + (h.url to (news.preview(h.url, h.title) ?: emptyList())) } }
                }.padding(horizontal = 16.dp, vertical = 8.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(h.title, style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            Text(listOfNotNull(runCatching { java.net.URL(h.website.ifEmpty { h.url }).host.removePrefix("www.") }.getOrNull(),
                                "${k(h.followers)} followers".takeIf { h.followers > 0 }, "%.0f a week".format(h.perWeek).takeIf { h.perWeek >= 1 },
                                agoShort(h.updated).takeIf { it.isNotEmpty() }?.let { "updated $it" }, h.language.uppercase().takeIf { it.isNotEmpty() && mode == "publishers" && locale.isEmpty() })
                                .joinToString(" · "), style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1,
                                overflow = TextOverflow.Ellipsis)
                        }
                        FilledTonalIconButton(onClick = {
                            adding = adding + h.url
                            scope.launch { news.addFeed(NewsFeed(category, h.title.take(60), h.url)) }
                        }, enabled = !added) { Icon(if (added) Icons.Filled.Check else Icons.Filled.Add, if (added) "Added" else "Add") }
                    }
                    if (h.description.isNotEmpty()) Text(h.description, style = MaterialTheme.typography.bodySmall, maxLines = 2, overflow = TextOverflow.Ellipsis,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    if (h.url in previews) {
                        when {
                            preview == null -> LinearProgressIndicator(Modifier.fillMaxWidth().padding(top = 6.dp))
                            preview.isEmpty() -> Text("Couldn't read this feed.", Modifier.padding(top = 4.dp), style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.error)
                            else -> preview.forEach { a ->
                                Text("• " + Headline.tame(a.title) + (agoShort(a.date).takeIf { it.isNotEmpty() }?.let { "  ($it)" } ?: ""),
                                    Modifier.padding(top = 3.dp), style = MaterialTheme.typography.bodySmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            }
                        }
                    } else Text("Tap to preview", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.primary)
                }
            }
            if (userFeeds.isNotEmpty()) {
                item { Header("Feeds you've added") }
                items(userFeeds, key = { "u" + it.url }) { f ->
                    ListItem(headlineContent = { Text(f.name, maxLines = 1, overflow = TextOverflow.Ellipsis) }, supportingContent = { Text(f.category) },
                        trailingContent = { IconButton(onClick = { news.removeFeed(f.url); adding = adding - f.url }) { Icon(Icons.Filled.Close, "Remove") } })
                }
            }
        }
    }
}
