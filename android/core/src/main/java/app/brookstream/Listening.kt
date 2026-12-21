package app.brookstream

import java.time.LocalDate
import kotlin.math.roundToLong

/** Only these daily totals and display names reach disk. IDs and playback positions stay in memory. */
internal data class ListeningKey(val day: LocalDate, val kind: String, val name: String)
internal data class ListeningTime(val played: Long = 0, val faster: Long = 0, val ads: Long = 0, val breaks: Long = 0) {
    operator fun plus(other: ListeningTime) = ListeningTime(played + other.played, faster + other.faster,
        ads + other.ads, breaks + other.breaks)
}

internal data class ListeningSample(
    val id: String, val kind: String, val name: String, val position: Long, val speed: Float,
    val clean: Boolean, val info: AdInfo?
)

/** Use elapsed realtime for listening, never the distance jumped by a seek or a change of copy. */
internal class ListeningMeter {
    private var last: ListeningSample? = null
    private var whenMs = 0L
    private val pending = mutableMapOf<ListeningKey, ListeningTime>()

    fun reset() {
        last = null
        pending.clear()
    }

    fun drain(): Map<ListeningKey, ListeningTime> = pending.toMap().also { pending.clear() }

    // On discontinuities end the old interval at the pre-seek position, then start at the new position.
    fun sample(now: Long, day: LocalDate, current: ListeningSample?, endPosition: Long? = null) {
        val prev = last
        val elapsed = now - whenMs
        last = current?.takeUnless { PrivateStream.isPrivate(it.id) }
        whenMs = now
        if (prev == null || elapsed <= 0) return
        val end = endPosition ?: current?.takeIf { it.id == prev.id && it.clean == prev.clean }?.position
            ?: prev.position
        var ads = 0L
        var breaks = 0L
        // A cut only saves time when playback crosses its seam in the edited file.
        if (prev.clean && end > prev.position) {
            var removed = 0L
            for (cut in prev.info?.cuts.orEmpty()) {
                val seam = (cut.start * 1000).roundToLong() - removed
                val length = (cut.length * 1000).roundToLong()
                if ((seam > prev.position || seam == 0L && prev.position == 0L) && seam <= end) {
                    ads += length
                    breaks++
                }
                removed += length
            }
        }
        val key = ListeningKey(day, prev.kind, prev.name)
        val faster = (elapsed * (prev.speed.toDouble() - 1).coerceAtLeast(0.0)).roundToLong()
        pending[key] = (pending[key] ?: ListeningTime()) + ListeningTime(elapsed, faster, ads, breaks)
    }

    /** Called only by the player's sponsor action, never by normal forward seeks. */
    fun sponsor(day: LocalDate, id: String, length: Long) {
        val item = last ?: return
        if (id != item.id || length <= 0) return
        val key = ListeningKey(day, item.kind, item.name)
        pending[key] = (pending[key] ?: ListeningTime()) + ListeningTime(ads = length, breaks = 1)
    }
}

internal fun Map<ListeningKey, ListeningTime>.since(first: LocalDate?, today: LocalDate) =
    filterKeys { (first == null || it.day >= first) && it.day <= today }
