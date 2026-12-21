package app.brookstream

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import java.io.File
import java.time.LocalDate
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow

/** One serial writer outlives the player service, so its final batch survives a service restart. */
internal object ListeningStore {
    val meter = ListeningMeter()
    val revision = MutableStateFlow(0L)
    val error = MutableStateFlow(false)
    private val worker = Dispatchers.IO.limitedParallelism(1)
    private val scope = CoroutineScope(SupervisorJob() + worker)
    private lateinit var file: File
    private val db by lazy {
        SQLiteDatabase.openOrCreateDatabase(file, null).apply {
            execSQL("""CREATE TABLE IF NOT EXISTS totals (
                day INTEGER, kind TEXT, name TEXT, played INTEGER, faster INTEGER, ads INTEGER, breaks INTEGER,
                PRIMARY KEY(day,kind,name))""")
        }
    }

    fun init(context: Context) {
        file = File(context.noBackupFilesDir, "listening.db")
    }

    fun flush() {
        val batch = meter.drain()
        if (batch.isEmpty()) return
        write {
            db.beginTransaction()
            try {
                for ((key, time) in batch) {
                    val fields = arrayOf<Any>(key.day.toEpochDay(), key.kind, key.name)
                    db.execSQL("INSERT OR IGNORE INTO totals VALUES (?,?,?,0,0,0,0)", fields)
                    db.execSQL("""UPDATE totals SET played=played+?, faster=faster+?, ads=ads+?, breaks=breaks+?
                        WHERE day=? AND kind=? AND name=?""",
                        arrayOf(time.played, time.faster, time.ads, time.breaks, *fields))
                }
                db.setTransactionSuccessful()
            } finally { db.endTransaction() }
        }
    }

    fun clear() {
        meter.reset()
        write { db.delete("totals", null, null) }
    }

    private fun write(action: () -> Unit) {
        scope.launch {
            try {
                action()
                error.value = false
                revision.value++
            } catch (_: android.database.SQLException) { error.value = true }
        }
    }

    suspend fun load(): Map<ListeningKey, ListeningTime> = withContext(worker) {
        try {
            db.rawQuery("SELECT day,kind,name,played,faster,ads,breaks FROM totals", null).use { c ->
                buildMap {
                    while (c.moveToNext()) {
                        put(ListeningKey(LocalDate.ofEpochDay(c.getLong(0)), c.getString(1), c.getString(2)),
                            ListeningTime(c.getLong(3), c.getLong(4), c.getLong(5), c.getLong(6)))
                    }
                }
            }
        } catch (_: android.database.SQLException) {
            error.value = true
            emptyMap()
        }
    }
}
