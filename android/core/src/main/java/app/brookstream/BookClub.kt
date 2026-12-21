package app.brookstream

import android.content.Context
import java.io.File
import java.util.UUID
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import org.json.JSONArray
import org.json.JSONObject

/** Optional, separate from statistics. Only continuous stretches between seeks are eligible. */
internal class BookClub(context: Context, private val client: StudioClient) {
    private val dir = File(context.noBackupFilesDir, "book-club")
    private val off = File(context.noBackupFilesDir,"book-club-off")
    val enabled = MutableStateFlow(!off.exists())
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val lock = Mutex()
    private var current: String? = null
    private var start = 0L

    init { scope.launch { lock.withLock { sendPending() } } }

    fun enable(on: Boolean) {
        if (on) off.delete() else off.createNewFile()
        enabled.value = on
        discard()
        if (!on) scope.launch { lock.withLock { dir.listFiles()?.forEach { it.delete() } } }
    }

    fun discard() { current = null }

    fun measure(repo: Repo, book: ListeningSample?, beforeSeek: Long?, position: Long) {
        if (!enabled.value || current == null && book == null) return
        val id = current
        val end = beforeSeek ?: position
        if (beforeSeek == null && id == book?.id && end - start < 120000L) return
        val from = (start + 999) / 1000
        val until = end / 1000
        current = book?.id
        start = position
        if (id == null || until - from < 10) return
        val at = System.currentTimeMillis() / 1000
        scope.launch {
            val e = repo.episode(id) ?: return@launch
            val title = repo.book(e.showId) ?: return@launch
            val part = title.chapters.indexOfFirst { it.id == id }
            if (part < 0) return@launch
            val lines = if (repo.hasText(title)) repo.extras(e).lines else emptyList()
            // Include only paragraphs with both estimated boundaries inside this span.
            val excerpt = lines.zipWithNext().filter { (a,b) -> a.start >= from && b.start <= until }
                .joinToString(" ") { it.first.text }.take(3000)
            val uid = UUID.randomUUID().toString()
            val row = JSONObject().put("id",uid).put("at",at).put("start",from).put("end",until)
                .put("book",title.show.title).put("bookId",e.showId).put("chapter",e.title)
                .put("part",part).put("excerpt",excerpt)
            runCatching {
                dir.mkdirs()
                if (!enabled.value) return@launch
                File(dir,uid).writeText(row.toString())
                lock.withLock { sendPending() }
            }
        }
    }

    private suspend fun sendPending() {
        if (!enabled.value || !Settings.recordListening) return
        val files = dir.listFiles()?.sortedBy { it.lastModified() } ?: return
        files.chunked(20).forEach { chunk ->
            if (!enabled.value || !Settings.recordListening) return
            val rows = JSONArray()
            for (f in chunk) {
                if (System.currentTimeMillis() - f.lastModified() < 7 * 86400000L) {
                    runCatching { JSONObject(f.readText()) }.getOrNull()?.let { rows.put(it) }
                }
            }
            if (rows.length() > 0 && runCatching { client.request("listening",JSONObject().put("segments",rows)) }.isFailure) return
            chunk.forEach { it.delete() }
        }
    }
}
