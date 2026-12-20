package app.brookstream

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.os.Handler
import android.os.Looper
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.exp
import kotlin.math.sin
import kotlin.random.Random

/**
 * A record player's tone arm, for when the player skips an ad by itself: the needle lifts as the
 * show fades out, and drops back onto the record (a soft thump and a little surface crackle) as it
 * fades back in. Made here, not recorded: short, quiet, and the same every time.
 */
object NeedleSound {
    const val RATE = 22_050
    /** Overall level: a hint under speech, not over it. */
    private const val GAIN = 0.55f

    /** About 0.4 s: the cue lever's click, then the stylus leaving the groove. */
    fun lift(rate: Int = RATE): FloatArray {
        val n = (rate * 0.40).toInt()
        val out = FloatArray(n)
        val rnd = Random(7)
        var low = 0f
        for (i in 0 until n) {
            val t = i.toFloat() / rate
            val noise = rnd.nextFloat() * 2 - 1
            low += 0.25f * (noise - low)                                    // softened noise
            val click = if (t < 0.03f) 0.10f * exp(-t / 0.006f) * (0.6f * sin(2 * PI * 1700 * t).toFloat() + 0.4f * noise) else 0f
            // The stylus zips out of the groove: a falling whistle, roughened by the noise.
            val z = t - 0.04f
            val zip = if (z in 0f..0.26f) {
                val env = sin(PI * z / 0.26f).toFloat()
                val freq = 900f - 2400f * z
                0.05f * env * sin(2 * PI * freq * z).toFloat() * (0.5f + 0.5f * abs(low) * 3)
            } else 0f
            val hiss = 0.025f * low * envelope(t, 0.02f, 0.38f)
            out[i] = click + zip + hiss + crackle(rnd, rate, 26f, 0.07f) * envelope(t, 0.0f, 0.36f)
        }
        return finish(out, rate)
    }

    /** About 0.55 s: the needle meets the record, then the groove's crackle before the show is back up. */
    fun drop(rate: Int = RATE): FloatArray {
        val n = (rate * 0.55).toInt()
        val out = FloatArray(n)
        val rnd = Random(11)
        var low = 0f
        for (i in 0 until n) {
            val t = i.toFloat() / rate
            val noise = rnd.nextFloat() * 2 - 1
            low += 0.15f * (noise - low)
            val thump = 0.24f * exp(-t / 0.035f) * sin(2 * PI * 58 * t).toFloat()
            val contact = 0.10f * exp(-t / 0.007f) * noise
            val surface = 0.035f * low * envelope(t, 0.03f, 0.55f)
            out[i] = thump + contact + surface + crackle(rnd, rate, 22f, 0.08f) * envelope(t, 0.04f, 0.52f)
        }
        return finish(out, rate)
    }

    /** Now and then a pop: [perSecond] on average, up to [level]. */
    private fun crackle(rnd: Random, rate: Int, perSecond: Float, level: Float): Float =
        if (rnd.nextFloat() < perSecond / rate) level * (0.3f + 0.7f * rnd.nextFloat()) * (if (rnd.nextBoolean()) 1 else -1) else 0f

    /** Rises over [rise] s, then falls to nothing at [end] s. */
    private fun envelope(t: Float, rise: Float, end: Float): Float = when {
        t >= end -> 0f
        rise > 0 && t < rise -> t / rise
        else -> 1f - (t - rise) / (end - rise)
    }

    /** Gain, and a short fade at both ends so neither clicks. */
    private fun finish(a: FloatArray, rate: Int): FloatArray {
        val edge = rate / 200
        for (i in a.indices) {
            val k = minOf(1f, i.toFloat() / edge, (a.size - 1 - i).toFloat() / edge)
            a[i] = (a[i] * GAIN * k).coerceIn(-1f, 1f)
        }
        return a
    }

    private val main by lazy { Handler(Looper.getMainLooper()) }
    private val liftPcm by lazy { pcm(lift()) }
    private val dropPcm by lazy { pcm(drop()) }

    fun playLift() = play(liftPcm)
    fun playDrop() = play(dropPcm)

    private fun pcm(a: FloatArray) = ShortArray(a.size) { (a[it] * Short.MAX_VALUE).toInt().toShort() }

    /** Plays beside the episode (the player keeps audio focus), then lets the track go. */
    private fun play(samples: ShortArray) {
        runCatching {
            val track = AudioTrack.Builder()
                .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
                .setAudioFormat(AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                    .setSampleRate(RATE).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                .setTransferMode(AudioTrack.MODE_STATIC)
                .setBufferSizeInBytes(samples.size * 2)
                .build()
            track.write(samples, 0, samples.size)
            track.play()
            main.postDelayed({ runCatching { track.stop(); track.release() } }, samples.size * 1000L / RATE + 200)
        }
    }
}
