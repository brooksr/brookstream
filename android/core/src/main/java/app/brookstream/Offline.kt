package app.brookstream

import android.content.Context
import androidx.work.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.TimeUnit

internal fun checkRange(value: String?, offset: Long, size: Long) {
    if (offset <= 0 || offset >= size || value != "bytes $offset-${size-1}/$size")
        throw java.io.IOException("Wrong resume interval")
}

internal data class Candidate(val id: String, val show: String, val published: Long, val started: Long = 0,
                              val done: Boolean = false, val queue: Int = -1, val familiar: Boolean = false)

internal fun selectOffline(rows: List<Candidate>, now: Long, limit: Int): List<String> {
    val cutoff = now - 14 * 86400L
    val ordered = rows.filter { !it.done && (it.queue >= 0 || it.started >= cutoff || it.published >= cutoff) }
        .sortedWith(compareBy<Candidate> { if (it.queue >= 0) it.queue else Int.MAX_VALUE }
            .thenByDescending { it.started }.thenByDescending { it.familiar }.thenByDescending { it.published })
    val priority = ordered.filter { it.queue >= 0 || it.started > 0 }
    return (priority + ordered.distinctBy { it.show } + ordered).map { it.id }.distinct().take(limit)
}

/** Only versioned MP3s from the home ad-free index live in this private directory. */
object Offline {
    private const val MIB = 1048576L
    private const val CAP = 600 * MIB
    private val owned = Regex("[a-f0-9]{12}-[0-9]+[.]mp3")
    private val mutex = Mutex()
    private lateinit var dir: File
    @Volatile var active: String? = null
    val saved = MutableStateFlow<Map<String, File>>(emptyMap())
    val status = MutableStateFlow("")

    fun init(c: Context) {
        dir = File(c.noBackupFilesDir, "podcast-audio").apply { mkdirs() }
        publish()
        if (Addons.current.server?.makesAdFree != true) return
        val work = PeriodicWorkRequestBuilder<OfflineWorker>(6, TimeUnit.HOURS)
            .setConstraints(constraints()).build()
        val prefs = c.getSharedPreferences("player", 0)
        // Revision 2 moved the worker to another class: work saved under the old name has to be replaced once.
        val policy = if (prefs.getInt("workRevision", 0) < 2) ExistingPeriodicWorkPolicy.CANCEL_AND_REENQUEUE else ExistingPeriodicWorkPolicy.KEEP
        WorkManager.getInstance(c).enqueueUniquePeriodicWork("offline-podcasts", policy, work)
        prefs.edit().putInt("workRevision", 2).apply()
        if (prefs.getInt("cacheRevision",0) < 2) {
            prefs.edit().putInt("cacheRevision",2).apply()
            request(c)
        }
    }

    private fun constraints() = Constraints.Builder().setRequiredNetworkType(NetworkType.UNMETERED)
        .setRequiresStorageNotLow(true).build()

    fun request(c: Context) {
        val work = OneTimeWorkRequestBuilder<OfflineWorker>().setConstraints(constraints()).build()
        WorkManager.getInstance(c).enqueueUniqueWork("fill-podcasts", ExistingWorkPolicy.KEEP, work)
    }

    private fun audio() = dir.listFiles().orEmpty().filter { it.isFile && owned.matches(it.name) }
    private fun version(id: String) = AdFree.info(id)?.takeIf { it.file }?.let { "$id-${it.at}.mp3" }
    private fun publish() {
        saved.value = audio().mapNotNull { f ->
            val id = f.name.substringBefore('-')
            if (f.name == version(id) && f.length() > 0) id to f else null
        }.toMap()
    }

    fun local(id: String): File? = saved.value[id]?.takeIf { it.name == version(id) && it.isFile }

    private suspend fun fetch(id: String, available: Long): Boolean {
        val name = version(id)?.takeIf(owned::matches) ?: return false
        val url = AdFree.url(id) ?: return false
        val tmp = File(dir, "incoming.part")
        tmp.delete()
        var expected = -1L
        try {
            // Retry interrupted reads at the last verified byte, only against the same media revision.
            for (attempt in 1..3) {
                currentCoroutineContext().ensureActive()
                if (version(id) != name || !Settings.adFree || Settings.offlineCount == 0) return false
                val conn = URL(url).openConnection() as HttpURLConnection
                try {
                    conn.connectTimeout = 5000
                    conn.readTimeout = 25000
                    conn.instanceFollowRedirects = false
                    conn.setRequestProperty("Accept-Encoding", "identity")
                    val offset = tmp.length()
                    if (offset > 0) conn.setRequestProperty("Range", "bytes=$offset-")
                    val resume = conn.responseCode == 206 && offset > 0
                    if (resume) {
                        checkRange(conn.getHeaderField("Content-Range"), offset, expected)
                    } else {
                        if (conn.responseCode != 200) throw java.io.IOException("HTTP ${conn.responseCode}")
                        if (conn.contentType.orEmpty().substringBefore(';') !in
                            setOf("audio/mpeg", "audio/mp3", "application/octet-stream")) return false
                        expected = conn.contentLengthLong
                        if (expected !in 1024L..minOf(available, 220*MIB, dir.usableSpace-1024*MIB)) {
                            android.util.Log.i("OfflineAudio","Outside storage budget ($expected bytes)")
                            return false
                        }
                    }
                    conn.inputStream.use { input ->
                        java.io.FileOutputStream(tmp, resume).buffered().use { out ->
                            val buffer = ByteArray(65536)
                            var total = if (resume) offset else 0L
                            while (total < expected) {
                                currentCoroutineContext().ensureActive()
                                val n = input.read(buffer)
                                if (n < 0) break
                                total += n
                                if (total > expected) throw java.io.IOException("oversized")
                                out.write(buffer, 0, n)
                            }
                        }
                    }
                    if (tmp.length() == expected) break
                } catch (e: java.io.IOException) {
                    android.util.Log.w("OfflineAudio","Read attempt $attempt: ${e.javaClass.simpleName} ${tmp.length()}/$expected")
                    if (attempt == 3) return false
                } finally { conn.disconnect() }
            }
            if (tmp.length() != expected || version(id) != name || !Settings.adFree || Settings.offlineCount == 0) {
                android.util.Log.w("OfflineAudio","Incomplete or replaced ${tmp.length()}/$expected")
                return false
            }
            java.nio.file.Files.move(tmp.toPath(), File(dir, name).toPath(), java.nio.file.StandardCopyOption.ATOMIC_MOVE)
            return true
        } finally { tmp.delete() }
    }

    suspend fun maintain(repo: Repo, connected: Boolean) = mutex.withLock {
        val now = System.currentTimeMillis()/1000
        val (queue, index) = repo.loadQueue()
        val queued = queue.drop(index).map { it.id }
        val progress = repo.progress.value
        val familiar = progress.values.map { it.showId }.toSet()
        val rows = repo.shows.value.flatMap { repo.episodes.value[it.id].orEmpty() }
            .filter { !it.youtubeOnly && version(it.id) != null }.map { e ->
                val p = progress[e.id]
                Candidate(e.id, e.showId, e.date, p?.takeIf { it.t > 0 }?.at ?: 0, p?.done == true,
                    queued.indexOf(e.id), e.showId in familiar)
            }
        val wanted = selectOffline(rows, now, Settings.offlineCount)
        File(dir,"incoming.part").delete()
        for (file in audio()) {
            val id = file.name.substringBefore('-')
            if (id == active) continue
            val expired = file.lastModified()/1000 < now - 14*86400 &&
                (progress[id]?.at ?: 0) < now - 14*86400 && id !in queued
            if (Settings.offlineCount == 0 || progress[id]?.done == true || expired ||
                (connected && (id !in wanted || version(id) != file.name))) file.delete()
        }
        publish()
        if (!connected || !Settings.adFree || Settings.offlineCount == 0) return@withLock
        var failed = 0
        try {
            for (id in wanted) {
                if (local(id) != null || saved.value.size >= Settings.offlineCount) continue
                status.value = "Saving episode ${saved.value.size + 1}…"
                try {
                    if (fetch(id, CAP - audio().sumOf { it.length() })) publish() else failed++
                } catch (e: java.io.IOException) {
                    android.util.Log.w("OfflineAudio","Save failed: ${e.javaClass.simpleName}")
                    failed++
                }
            }
        } finally {
            android.util.Log.i("OfflineAudio","Saved ${saved.value.size} of ${wanted.size}, $failed skipped")
            status.value = if (failed > 0) "$failed unavailable or too large" else ""
        }
    }
}

class OfflineWorker(c: Context, params: WorkerParameters) : CoroutineWorker(c, params) {
    override suspend fun doWork() = withContext(Dispatchers.IO) {
        val repo = (applicationContext as BrookstreamApp).repo
        val connected = Settings.offlineCount > 0 && Settings.adFree && repo.offlineCatalog()
        Offline.maintain(repo, connected)
        Result.success()
    }
}
