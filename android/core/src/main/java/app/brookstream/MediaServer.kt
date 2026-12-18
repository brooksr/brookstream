package app.brookstream

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/**
 * Your media server: audiobooks (/books.json), music (/music/...) and video (/video/library) you own.
 * [Addons.mediaServerUrls] lists its addresses, say the home network's first and then a VPN's;
 * the first that answers is remembered.
 */
object MediaServer {
    private val bases get() = Addons.current.mediaServerUrls.map { it.trim().trimEnd('/') }.filter { it.isNotEmpty() }
    @Volatile private var good: String? = null

    val configured get() = bases.isNotEmpty()

    /** A link to [path] on the add-on, at the address that last answered . */
    fun url(path: String): String = (good ?: bases.firstOrNull() ?: "") + path

    /** Rewrites the add-on's own LAN links (part URLs, covers) to the address that answered. */
    fun localize(url: String): String {
        val b = good ?: return url
        val lan = bases.firstOrNull() ?: return url
        return if (url.startsWith(lan) && b != lan) b + url.removePrefix(lan) else url
    }

    private fun call(base: String, path: String, method: String, body: String?, timeout: Int): String? {
        val c = URL(base + path).openConnection() as HttpURLConnection
        c.connectTimeout = 4000
        c.readTimeout = timeout
        c.requestMethod = method
        c.setRequestProperty("User-Agent", "Brookstream/1.0 (Android)")
        if (body != null) {
            c.doOutput = true
            c.setRequestProperty("Content-Type", "application/json")
            c.outputStream.use { it.write(body.toByteArray()) }
        }
        return try {
            val text = (if (c.responseCode in 200..299) c.inputStream else c.errorStream)?.bufferedReader()?.readText()
            if (c.responseCode in 200..299) text else throw IllegalStateException(
                runCatching { JSONObject(text ?: "").optString("error") }.getOrNull().orEmpty().ifEmpty { "HTTP ${c.responseCode}" })
        } finally { c.disconnect() }
    }

    /** The response body, trying the remembered address first. Throws with the add-on's error message. */
    suspend fun request(path: String, method: String = "GET", body: String? = null, timeout: Int = 30000): String = withContext(Dispatchers.IO) {
        var last: Exception = IllegalStateException("No media server is set up.")
        for (b in listOfNotNull(good) + bases.filter { it != good }) {
            try {
                val text = call(b, path, method, body, timeout) ?: ""
                good = b
                return@withContext text
            } catch (e: IllegalStateException) {
                good = b; throw e          // it answered, with an error
            } catch (e: Exception) {
                last = e
            }
        }
        throw IllegalStateException("Couldn't reach the media server (${last.message ?: last.javaClass.simpleName}).")
    }
}
