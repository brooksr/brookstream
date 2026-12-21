package app.brookstream

import android.app.Application

/**
 * The app. A private build extends it and overrides [addons] to add its own features.
 */
open class BrookstreamApp : Application() {
    open fun addons(): Addons = Addons()

    override fun onCreate() {
        Addons.current = addons()
        super.onCreate()
        Settings.init(this)
        ListeningStore.init(this)
        AdFree.init(this)
        Offline.init(this)
        // The server may have gained features (a model, media folders, a TMDB key) since it was set up.
        Thread { BrookstreamServer.recheck() }.start()
    }

    val repo: Repo by lazy { Repo(this) }
    val news: News by lazy { News(this) }
    val radio: Radio by lazy { Radio(this) }
    val watch: Watch by lazy { Watch(this) }
}
