package app.brookstream

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import java.time.LocalDate
import java.time.format.DateTimeFormatter

internal fun listeningDuration(ms: Long): String {
    val seconds = ms / 1000
    return when {
        ms == 0L -> "0m"
        seconds == 0L -> "<1s"
        seconds < 60 -> "${seconds}s"
        seconds < 3600 -> "${seconds / 60}m ${seconds % 60}s"
        else -> "${seconds / 3600}h ${seconds / 60 % 60}m"
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun ListeningScreen(close: () -> Unit) {
    BackHandler(onBack = close)
    var period by rememberSaveable { mutableStateOf("7 days") }
    var confirm by rememberSaveable { mutableStateOf(false) }
    val revision by ListeningStore.revision.collectAsState()
    val error by ListeningStore.error.collectAsState()
    var history by remember { mutableStateOf<Map<ListeningKey, ListeningTime>?>(null) }
    LaunchedEffect(Unit) { ListeningStore.flush() }
    LaunchedEffect(revision) { history = ListeningStore.load() }
    val today = LocalDate.now()
    val first = when (period) {
        "Today" -> today
        "7 days" -> today.minusDays(6)
        "30 days" -> today.minusDays(29)
        "Year" -> today.withDayOfYear(1)
        else -> null
    }
    val rows = remember(history, first, today) { history.orEmpty().since(first, today) }
    val total = rows.values.fold(ListeningTime(), ListeningTime::plus)
    Scaffold(topBar = {
        TopAppBar(title = { Text("Listening statistics") }, navigationIcon = {
            IconButton(onClick = close) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back to settings") }
        })
    }) { pad ->
        Column(Modifier.padding(pad).fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = 24.dp)) {
            Choices(listOf("Today", "7 days", "30 days", "Year", "All").map { it to it }, period) { period = it }
            if (error) Text("Couldn’t access local statistics.", Modifier.padding(16.dp), color = MaterialTheme.colorScheme.error)
            if (history == null) LinearProgressIndicator(Modifier.fillMaxWidth())
            else if (total.played == 0L) {
                Text("No listening recorded for this period. Totals start with playback on this device.",
                    Modifier.padding(16.dp))
            } else {
                Card(Modifier.fillMaxWidth().padding(16.dp)) {
                    Column(Modifier.padding(16.dp)) {
                        Text("Listening time", style = MaterialTheme.typography.labelLarge)
                        Text(listeningDuration(total.played), style = MaterialTheme.typography.headlineLarge,
                            fontWeight = FontWeight.Bold)
                        val days = rows.keys.map { it.day }.distinct().size
                        val active = if (days == 1) "1 active day" else "$days active days"
                        val skips = if (total.breaks == 1L) "1 ad break" else "${total.breaks} ad breaks"
                        Text("$active · $skips skipped",
                            style = MaterialTheme.typography.bodyMedium)
                    }
                }
                Section("By library")
                val libraries = rows.entries.groupBy { it.key.kind }
                for ((kind, items) in libraries.entries.sortedByDescending { it.value.sumOf { row -> row.value.played } }) {
                    val duration = items.sumOf { it.value.played }
                    StatLine(kind, duration, duration.toFloat() / total.played)
                }
                Section("Estimated time saved")
                StatLine("Ads removed or skipped", total.ads)
                StatLine("Faster playback", total.faster)
                Text("Ad time counts cuts crossed and sponsor skips at 1×. Speed savings count only audio played above 1×.",
                    Modifier.padding(horizontal = 16.dp), style = MaterialTheme.typography.bodySmall)
                if (period != "Today") {
                    Section("Last 7 days")
                    val daily = rows.entries.groupBy { it.key.day }.mapValues { (_, items) -> items.sumOf { it.value.played } }
                    val peak = daily.values.max().coerceAtLeast(1)
                    for (i in 0L..6L) {
                        val day = today.minusDays(i)
                        if (first != null && day < first) break
                        val time = daily[day] ?: 0L
                        StatLine(day.format(DateTimeFormatter.ofPattern("EEE, MMM d")), time, time.toFloat() / peak)
                    }
                }
                for ((kind, title) in listOf("Podcasts" to "Top shows", "Books" to "Top books",
                        "Music" to "Top artists", "Radio" to "Top stations")) {
                    val group = libraries[kind] ?: continue
                    Section(title)
                    val ranked = group.groupBy { it.key.name }.mapValues { (_, items) -> items.sumOf { it.value.played } }
                    ranked.entries.sortedByDescending { it.value }.take(5).forEach { StatLine(it.key, it.value) }
                }
            }
            Section("Privacy")
            Toggle("Record listening", "Daily totals on this device only. Private previews are excluded.",
                Settings.recordListening) { Settings.recordListening = it }
            TextButton(onClick = { confirm = true }, enabled = !history.isNullOrEmpty(), modifier = Modifier.padding(horizontal = 8.dp)) {
                Text("Clear all statistics", color = MaterialTheme.colorScheme.error)
            }
        }
    }
    if (confirm) AlertDialog(onDismissRequest = { confirm = false }, title = { Text("Clear all statistics?") },
        text = { Text("This removes all listening totals on this device. Your playback positions and queue stay intact.") },
        confirmButton = { TextButton(onClick = { ListeningStore.clear(); confirm = false }) { Text("Clear") } },
        dismissButton = { TextButton(onClick = { confirm = false }) { Text("Cancel") } })
}

@Composable
private fun StatLine(label: String, ms: Long, fraction: Float? = null) {
    Column(Modifier.padding(horizontal = 16.dp, vertical = 6.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(label, Modifier.weight(1f))
            Text(listeningDuration(ms), fontWeight = FontWeight.Medium)
        }
        if (fraction != null) LinearProgressIndicator(progress = { fraction },
            modifier = Modifier.fillMaxWidth().padding(top = 5.dp))
    }
}
