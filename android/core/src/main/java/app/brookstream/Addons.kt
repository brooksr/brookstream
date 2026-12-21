package app.brookstream

import android.content.Context
import androidx.compose.runtime.Composable
import androidx.media3.common.MediaItem
import kotlinx.coroutines.flow.StateFlow
import org.json.JSONObject

/**
 * What a build adds on top of Brookstream. The public app uses these defaults: no home server, no media
 * server, nothing extra. A private build subclasses this and sets [current] first thing in its Application
 * (see [BrookstreamApp.addons]), so the core code never needs to know what it is.
 */
open class Addons {
    /** Optional private studio. Credentials stay in the owner's app storage. */
    open fun studio(context: Context): StudioConnection? = null

    /** Keeps the shared show list and listening progress, and serves ad-free copies; null when there's none.
     *  By default, the Brookstream server set in Settings. */
    open val server: HomeServer? get() = BrookstreamServer.fromSettings()

    /** Settings offers a Brookstream server address and token (off when the build brings its own server). */
    open val serverSetup: Boolean get() = true

    /** Your media server's addresses (see [MediaServer]), the preferred first: audiobooks, music and video you own. */
    open val mediaServerUrls: List<String> get() = listOfNotNull(BrookstreamServer.fromSettings()?.mediaUrl)

    /** What to call the media server in the app ("your server", "the laptop"). */
    open val mediaServerName: String get() = "your server"

    /**
     * An extra hint on Watch, for where else the build's titles show up: [where] is "local" (the media server's
     * list), "local-card" (one of its titles), "saved" (My list) or "elsewhere" (titles on none of your services).
     */
    open fun watchHint(where: String): String = ""

    /** Where "Nearby" radio is; null lists the most played stations in the phone's country instead. */
    open val home: Place? get() = null

    /** Whether [Finder] does anything: false hides the Find buttons on Books, Music and Watch. */
    open val canFind: Boolean get() = false

    /** A sheet to find media of [kind] and add it to your media server. [started]: something was added. */
    @Composable
    open fun Finder(kind: FindKind, repo: Repo, onDismiss: () -> Unit, started: () -> Unit, playAudio: (List<MediaItem>) -> Unit) {}

    /** More buttons beside "Open" on an Internet Archive result in Relax → Find. */
    @Composable
    open fun ArchiveActions(item: ArchiveItem) {}

    /** Appended to the Relax → Find hint, to explain [ArchiveActions]. */
    open val archiveHint: String get() = ""

    /** More about Watch titles, from your own service; null for none. */
    open val watchSources: WatchSources? get() = null

    /** My list changed: the saved titles' ids, newest last. */
    open fun savedChanged(context: Context, ids: List<String>) {}

    /** More sections at the end of Settings, before About. */
    @Composable
    open fun SettingsSections(repo: Repo) {}

    /** After the version in Settings → About, e.g. " · home build". */
    open val buildNote: String get() = ""

    companion object {
        @Volatile
        var current: Addons = Addons()
    }
}

/** A place for nearby radio. [radioFilter]: Radio Browser's station search parameters to start from, like "countrycode=US". */
data class Place(val name: String, val latitude: Double, val longitude: Double, val radioFilter: String = "")

/** Kinds of media [Addons.Finder] can look for. */
enum class FindKind { BOOKS, MUSIC, VIDEO }

/**
 * A server that keeps a household's shared state: the show list and episode files (published under [file]),
 * listening progress and other small records (by key, see [read]), and ad-free copies.
 */
interface HomeServer {
    /** As shown in messages, like "the server". */
    val label: String

    /** The URL of a published file, [path] like "podcasts/podcasts.json" or "podcasts/adfree/". */
    fun file(path: String): String

    /**
     * A shared record's data, or null when it doesn't exist yet. Throws when the server can't be reached.
     * Keys: "progress", "skips", "adfree-requests", "cast".
     */
    fun read(key: String): JSONObject?

    /** Replaces a shared record; [summary] is a short state such as a count or a title. Throws on failure. */
    fun write(key: String, data: JSONObject, summary: String)

    /** Whether the server answers at all. */
    fun reachable(): Boolean

    /** Requests for ad-free copies are taken, and skips are learned from. */
    val makesAdFree: Boolean get() = true

    /** The app's subscriptions go to the "subscriptions" record ({"shows": [...]}), and the server follows those feeds. */
    val takesSubscriptions: Boolean get() = false

    /** The server publishes watch/watch.json, so the Watch tab shows. */
    val hasWatch: Boolean get() = !takesSubscriptions

    /** Something (a TV app) plays what's written to the "cast" record. */
    val canCast: Boolean get() = false

    /** Headers for the server's requests (a token). */
    fun headers(): Map<String, String> = emptyMap()
}

/** What your own service knows about Watch titles: say, whether and how it can get one. */
interface WatchSources {
    /** The Watch chip for titles on none of your streaming services. */
    val chipLabel: String
    /** Changes whenever the answers do, so lists redraw. */
    val version: StateFlow<Int>
    /** "Checking 120 of 337" while the service works through the list; null otherwise. */
    val checking: String?
    suspend fun refresh()
    /** A short badge for a title's row ("stream", "download"), or "". */
    fun use(t: Title, saved: Boolean): String
    /** One line under a title on none of your services, or null. */
    fun note(t: Title, saved: Boolean): String?
    /** A card on the title's page. [onServer]: your media server already has it. */
    @Composable
    fun Card(watch: Watch, t: Title, saved: Boolean, onServer: Boolean, downloads: List<LaptopDownload>)
}
