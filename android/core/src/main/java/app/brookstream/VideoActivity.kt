package app.brookstream

import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.core.content.edit
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.exoplayer.DefaultRenderersFactory
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import io.github.anilbeesetti.nextlib.media3ext.ffdecoder.FfmpegSubtitleExtractorsFactory
import io.github.anilbeesetti.nextlib.media3ext.ffdecoder.NextRenderersFactory
import io.github.anilbeesetti.nextlib.media3ext.ffdecoder.withFfmpegSubtitles
import androidx.media3.ui.PlayerView
import android.widget.Toast

/**
 * Plays a movie or episode from your media server (Watch → Local Media), full screen.
 * Extras: url (the add-on's /v/<id>/<name>), title, id (for resuming where you left off), and private: a stream
 * previewed from Find or Watch, which keeps no resume point and no thumbnail in recent apps.
 */
class VideoActivity : ComponentActivity() {
    private var player: ExoPlayer? = null
    private val prefs by lazy { getSharedPreferences("video", 0) }
    private val key get() = "pos-" + intent.getStringExtra("id").orEmpty()
    private val private get() = intent.getBooleanExtra("private", false)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        if (private && android.os.Build.VERSION.SDK_INT >= 33) setRecentsScreenshotEnabled(false)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        WindowInsetsControllerCompat(window, window.decorView).apply {
            hide(WindowInsetsCompat.Type.systemBars())
            systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        }
        val url = intent.getStringExtra("url") ?: return finish()
        // Files play as they are (whatever the server has): FFmpeg steps in for audio the phone can't decode
        // (DTS, TrueHD, sometimes AC3/EAC3) and for ASS/PGS/VobSub subtitles; the phone's own decoders still go first.
        val sources = DefaultDataSource.Factory(this)
        val p = ExoPlayer.Builder(this)
            .setRenderersFactory(NextRenderersFactory(this).setExtensionRendererMode(DefaultRenderersFactory.EXTENSION_RENDERER_MODE_ON))
            .setMediaSourceFactory(DefaultMediaSourceFactory(this, FfmpegSubtitleExtractorsFactory()).setDataSourceFactory(sources).withFfmpegSubtitles(sources))
            .setAudioAttributes(AudioAttributes.Builder().setUsage(C.USAGE_MEDIA).setContentType(C.AUDIO_CONTENT_TYPE_MOVIE).build(), true)   // pauses a podcast
            .build()
        player = p
        val view = PlayerView(this).apply { this.player = p; keepScreenOn = true; setShowSubtitleButton(true) }
        setContentView(view)
        p.setMediaItem(MediaItem.Builder().setUri(url)
            .setMediaMetadata(MediaMetadata.Builder().setTitle(intent.getStringExtra("title")).build()).build())
        val resume = savedInstanceState?.getLong("pos") ?: if (private) 0L else prefs.getLong(key, 0L)
        if (resume > 0) p.seekTo(resume)
        p.addListener(object : Player.Listener {
            override fun onPlayerError(error: PlaybackException) {
                Toast.makeText(this@VideoActivity, if (private) "Can't stream this: " + (if (error.errorCode in 3000..4999) "a format the phone can't play" else if (error.errorCode in 2000..2999) "the server stopped sending it" else error.errorCodeName) + "." else "Can't play this here: ${error.errorCodeName}.", Toast.LENGTH_LONG).show()
            }
            override fun onPlaybackStateChanged(state: Int) {
                if (state == Player.STATE_ENDED && !private) prefs.edit { remove(key) }
            }
        })
        p.prepare()
        p.playWhenReady = true
    }

    private fun savePosition() {
        if (private) return
        val p = player ?: return
        val pos = p.currentPosition
        // Near the end counts as watched.
        prefs.edit { if (p.duration > 0 && pos > p.duration - 60_000) remove(key) else if (pos > 10_000) putLong(key, pos) }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        player?.let { outState.putLong("pos", it.currentPosition) }
    }

    override fun onStop() {
        super.onStop()
        savePosition()
        player?.pause()
    }

    override fun onDestroy() {
        savePosition()
        player?.release()
        player = null
        super.onDestroy()
    }
}
