package app.brookstream

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs

class NeedleSoundTest {
    private fun peak(a: FloatArray, from: Int = 0, to: Int = a.size) = (from until to).maxOf { abs(a[it]) }

    @Test
    fun shortQuietAndSilentAtTheEnds() {
        val rate = NeedleSound.RATE
        for ((sound, secs) in listOf(NeedleSound.lift() to 0.40, NeedleSound.drop() to 0.55)) {
            assertEquals((rate * secs).toInt(), sound.size)
            val p = peak(sound)
            assertTrue("audible: $p", p > 0.03f)
            assertTrue("a hint, not a bang: $p", p < 0.3f)
            assertEquals(0f, sound.first(), 0f)
            assertEquals(0f, sound.last(), 0f)
            assertTrue("dies away", peak(sound, sound.size - rate / 20) < 0.02f)
        }
    }

    @Test
    fun theDropStartsWithItsThump() {
        val drop = NeedleSound.drop()
        val rate = NeedleSound.RATE
        assertTrue(peak(drop, 0, rate / 10) > 2 * peak(drop, rate / 4))
    }

    @Test
    fun sameEveryTime() {
        assertArrayEquals(NeedleSound.lift(), NeedleSound.lift(), 0f)
        assertArrayEquals(NeedleSound.drop(), NeedleSound.drop(), 0f)
    }
}
