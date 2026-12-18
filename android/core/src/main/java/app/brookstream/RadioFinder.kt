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
import androidx.compose.material.icons.filled.Place
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.launch

private val RB_COUNTRIES = listOf("" to "Any country", "US" to "United States", "GB" to "United Kingdom", "CA" to "Canada", "AU" to "Australia",
    "IE" to "Ireland", "NZ" to "New Zealand", "FR" to "France", "DE" to "Germany", "NL" to "Netherlands", "IT" to "Italy", "ES" to "Spain",
    "MX" to "Mexico", "BR" to "Brazil", "JP" to "Japan", "KR" to "South Korea", "IN" to "India", "ZA" to "South Africa")
private val RB_LANGUAGES = listOf("" to "Any language", "english" to "English", "spanish" to "Spanish", "french" to "French", "german" to "German",
    "italian" to "Italian", "portuguese" to "Portuguese", "dutch" to "Dutch", "japanese" to "Japanese", "korean" to "Korean")
private val RB_CODECS = listOf("" to "Any format", "MP3" to "MP3", "AAC" to "AAC", "AAC+" to "AAC+", "OGG" to "Ogg", "FLAC" to "FLAC")
private val RB_BITRATES = listOf(0 to "Any quality", 64 to "64k+", 128 to "128k+", 192 to "192k+", 256 to "256k+", 320 to "320k+")
private val RB_ORDERS = listOf("clickcount" to "Most played", "votes" to "Most liked", "clicktrend" to "Trending", "name" to "A–Z")

/**
 * Find stations: Radio Browser (about 50,000 internet stations; name, genre, country, language, format, quality, sort)
 * or Radio Garden (stations on a globe; search a station or a city, then list that city's stations).
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun RadioFinderSheet(radio: Radio, current: String?, playing: Boolean, onDismiss: () -> Unit, play: (Station) -> Unit) {
    val scope = rememberCoroutineScope()
    val favs by radio.favorites.collectAsStateWithLifecycle()
    var garden by rememberSaveable { mutableStateOf(false) }
    var name by rememberSaveable { mutableStateOf("") }
    var tag by rememberSaveable { mutableStateOf("") }
    var country by rememberSaveable { mutableStateOf("") }
    var language by rememberSaveable { mutableStateOf("") }
    var codec by rememberSaveable { mutableStateOf("") }
    var bitrate by rememberSaveable { mutableStateOf(0) }
    var order by rememberSaveable { mutableStateOf("clickcount") }
    var everything by rememberSaveable { mutableStateOf(false) }
    var stations by remember { mutableStateOf<List<Station>?>(null) }
    var places by remember { mutableStateOf<List<Radio.Place>>(emptyList()) }
    var place by remember { mutableStateOf<Radio.Place?>(null) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    fun run() {
        loading = true; error = null; place = null
        scope.launch {
            if (garden) {
                val r = if (name.isBlank()) null else radio.gardenSearch(name)
                stations = r?.first; places = r?.second.orEmpty()
                if (name.isNotBlank() && r == null) error = "Couldn't reach Radio Garden."
            } else {
                // A language or country pick means other languages are wanted, so the usual English-only rule steps aside.
                stations = radio.find(name, tag, country, language, codec, bitrate, order,
                    englishOnly = !everything && language.isEmpty() && (country.isEmpty() || country in setOf("US", "GB", "CA", "AU", "IE", "NZ")))
                places = emptyList()
                if (stations == null) error = "Couldn't reach Radio Browser."
            }
            loading = false
        }
    }
    LaunchedEffect(garden, country, language, codec, bitrate, order, everything) { if (!garden || name.isNotBlank()) run() }

    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
            Text("Find stations", style = MaterialTheme.typography.titleLarge)
            SingleChoiceSegmentedButtonRow(Modifier.padding(top = 8.dp).fillMaxWidth()) {
                listOf(false to "Radio Browser", true to "Radio Garden").forEachIndexed { i, (v, label) ->
                    SegmentedButton(garden == v, { garden = v; stations = null; places = emptyList(); place = null },
                        SegmentedButtonDefaults.itemShape(i, 2), icon = {}) { Text(label) }
                }
            }
            Text(if (garden) "Stations around the world by place. Search a station or a city." else "About 50,000 internet stations. Filters narrow it down.",
                Modifier.padding(top = 4.dp), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            OutlinedTextField(name, { name = it }, Modifier.fillMaxWidth().padding(top = 8.dp), singleLine = true,
                placeholder = { Text(if (garden) "Station or city, e.g. Tokyo" else "Station name") }, leadingIcon = { Icon(Icons.Filled.Search, null) },
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search), keyboardActions = KeyboardActions(onSearch = { run() }),
                trailingIcon = { if (loading) CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp) })
            if (!garden) OutlinedTextField(tag, { tag = it }, Modifier.fillMaxWidth().padding(top = 4.dp), singleLine = true,
                placeholder = { Text("Genre or tag, e.g. jazz, npr, 80s") },
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search), keyboardActions = KeyboardActions(onSearch = { run() }))
        }
        if (!garden) Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 12.dp, vertical = 4.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            PickChip("Most played", RB_ORDERS, order) { order = it }
            PickChip("Any country", RB_COUNTRIES, country) { country = it }
            PickChip("Any language", RB_LANGUAGES, language) { language = it }
            PickChip("Any format", RB_CODECS, codec) { codec = it }
            PickChip("Any quality", RB_BITRATES, bitrate) { bitrate = it }
            FilterChip(everything, { everything = !everything }, { Text("Include all languages & religious") })
        }
        error?.let { Text(it, Modifier.padding(horizontal = 16.dp), color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall) }
        LazyColumn(Modifier.fillMaxWidth().heightIn(max = 620.dp), contentPadding = PaddingValues(bottom = 24.dp)) {
            if (garden && place == null && places.isNotEmpty()) {
                item { Header("Places") }
                items(places, key = { "p" + it.id }) { pl ->
                    ListItem(headlineContent = { Text(pl.title) }, supportingContent = { Text(listOfNotNull(pl.country, "${pl.count} stations".takeIf { pl.count > 0 }).joinToString(" · ")) },
                        leadingContent = { Icon(Icons.Filled.Place, null) },
                        modifier = Modifier.clickable {
                            place = pl; loading = true
                            scope.launch { stations = radio.gardenPlace(pl.id); if (stations == null) error = "Couldn't reach Radio Garden."; loading = false }
                        })
                }
            }
            stations?.let { list ->
                item { Header(when {
                    place != null -> "${place!!.title} · ${list.size} stations"
                    list.isEmpty() -> "No stations found."
                    else -> "${list.size} stations"
                }) }
                if (place != null) item { TextButton(onClick = { place = null; run() }, Modifier.padding(horizontal = 8.dp)) { Text("← Back to results") } }
                items(list, key = { it.id }) { st ->
                    StationRow(st, st.id == current, st.id == current && playing, favs.any { it.id == st.id }, { play(st) }) { radio.toggleFavorite(st) }
                }
            }
        }
    }
}
