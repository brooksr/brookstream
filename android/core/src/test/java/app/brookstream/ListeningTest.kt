package app.brookstream

import java.time.LocalDate
import org.junit.Assert.*
import org.junit.Test

class ListeningTest {
    private val day = LocalDate.of(2026, 1, 1)
    private val meter = ListeningMeter()
    private val key = ListeningKey(day, "Podcasts", "Example")
    private val episode = ListeningSample("episode", key.kind, key.name, 0, 1f, false, null)
    private val copy = episode.copy(clean = true, info = AdInfo(0, true, 60.0, 100.0,
        listOf(Cut(0.0, 10.0, "host"), Cut(12.0, 42.0, "host")), emptyList()))

    @Test fun activeTimeExcludesPauseAndBufferingAndUsesTheOldSpeed() {
        meter.sample(0, day, episode.copy(speed = 1.5f))
        meter.sample(2000, day, episode.copy(position = 3000, speed = 0.8f))
        meter.sample(3000, day, null, 3800)
        meter.sample(9000, day, episode)
        meter.sample(10000, day, null, 1000)
        assertEquals(ListeningTime(4000, 1000), meter.drain()[key])
    }

    @Test fun cleanCopyCountsOnlySeamsPlayedAcross() {
        meter.sample(0, day, copy)
        meter.sample(1000, day, copy.copy(position = 1000))
        meter.sample(2000, day, copy.copy(position = 2000))
        meter.sample(3000, day, copy.copy(position = 3000))
        assertEquals(ListeningTime(3000, 0, 40000, 2), meter.drain()[key])
    }

    @Test fun ordinarySeeksAndSwitchingCopiesDoNotClaimAdSavings() {
        meter.sample(0, day, episode)
        meter.sample(500, day, copy.copy(position = 500), 500)
        meter.sample(1000, day, copy.copy(position = 50000), 1000)
        meter.sample(1500, day, null, 50500)
        assertEquals(ListeningTime(1500), meter.drain()[key])
    }

    @Test fun explicitSponsorSkipsAreSeparateFromSpeedAndRejectStaleItems() {
        meter.sample(0, day, episode.copy(speed = 2f))
        meter.sponsor(day, "previous", 10000)
        meter.sponsor(day, episode.id, 12000)
        meter.sample(1000, day, null, 2000)
        assertEquals(ListeningTime(1000, 1000, 12000, 1), meter.drain()[key])
    }

    @Test fun privatePlaybackAndClearedSamplesLeaveNothingBehind() {
        meter.sample(0, day, episode)
        meter.sample(5000, day, episode)
        meter.reset()
        meter.sample(8000, day, episode.copy(id = "stream:preview"))
        meter.sponsor(day, "stream:preview", 20000)
        meter.sample(10000, day, null)
        assertTrue(meter.drain().isEmpty())
    }

    @Test fun flushKeepsCurrentIntervalAndDateRangesAreInclusive() {
        meter.sample(0, day, episode)
        meter.sample(1000, day, episode)
        assertEquals(ListeningTime(1000), meter.drain()[key])
        meter.sample(2000, day, episode.copy(id = "song", kind = "Music", name = "Example"), 2000)
        meter.sample(3000, day.plusDays(1), null, 1000)
        val data = meter.drain()
        assertEquals(2, data.size)
        assertEquals(ListeningTime(1000), data.since(null, day)[key])
        assertEquals("Music", data.since(day.plusDays(1), day.plusDays(1)).keys.single().kind)
        assertTrue(meter.drain().isEmpty())
    }
}
