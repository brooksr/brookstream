package app.brookstream

import android.net.Uri
import android.os.Bundle
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import org.json.JSONObject

/** An album in your media server's music library. */
data class Album(val id: String, val name: String, val artist: String, val year: Int, val art: String)

/** A track; [url] is the file itself through your media server (played as it is). */
data class Track(val id: String, val name: String, val artist: String, val album: String, val albumId: String,
                 val art: String, val secs: Int, val url: String)

/** The Music tab's Library shelf: your media server's music, while it can be reached. */
object MusicLibrary {
    /** Media IDs of tracks in the player; no place is kept for them (unlike episodes and books). */
    const val PREFIX = "music:"

    suspend fun albums(q: String = ""): List<Album> {
        val a = JSONObject(MediaServer.request("/music/albums?q=" + Uri.encode(q), timeout = 20000)).getJSONArray("albums")
        return (0 until a.length()).map { a.getJSONObject(it) }.map {
            Album(it.getString("id"), it.optString("name"), it.optString("artist"), it.optInt("year"), MediaServer.localize(it.optString("art")))
        }
    }

    suspend fun tracks(albumId: String) = parse(MediaServer.request("/music/album/$albumId", timeout = 20000))
    suspend fun shuffle(n: Int = 100) = parse(MediaServer.request("/music/shuffle?n=$n", timeout = 20000))

    private fun parse(text: String): List<Track> {
        val a = JSONObject(text).getJSONArray("tracks")
        return (0 until a.length()).map { a.getJSONObject(it) }.map {
            Track(it.getString("id"), it.optString("name"), it.optString("artist"), it.optString("album"), it.optString("albumId"),
                MediaServer.localize(it.optString("art")), it.optInt("secs"), MediaServer.localize(it.optString("url")))
        }
    }

    fun item(t: Track): MediaItem = MediaItem.Builder()
        .setMediaId(PREFIX + t.id)
        .setUri(t.url)
        .setRequestMetadata(MediaItem.RequestMetadata.Builder().setMediaUri(Uri.parse(t.url)).build())
        .setMediaMetadata(MediaMetadata.Builder()
            .setTitle(t.name)
            .setArtist(t.artist)
            .setAlbumTitle(t.album)
            .setArtworkUri(t.art.takeIf { it.isNotEmpty() }?.let { Uri.parse(it) })
            .setMediaType(MediaMetadata.MEDIA_TYPE_MUSIC)
            .setIsBrowsable(false).setIsPlayable(true)
            .setExtras(Bundle().apply { putString("showId", "music") })
            .build())
        .build()
}
