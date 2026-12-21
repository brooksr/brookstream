# Brookstream for Android

An all-in-one listening app: podcasts with ad-free copies and sponsor skips, LibriVox audiobooks, live radio (Radio Browser, Radio Garden, SomaFM), relaxing sounds, RSS news without an algorithm, and a Watch list of what's on your streaming services (TMDB). It also works with Android Auto and the phone's assistant ("play … on Brookstream").

> **Status:** early. The app works on its own: subscriptions, feeds and progress stay on the phone. Connect the optional [Brookstream server](../server/README.md) in Settings → Server to share shows and progress across devices. Depending on how it's set up, it also brings ad-free copies, your own books, music and video, and the Watch list. The app asks the server what it offers (its `/api/ping` features) and shows only those parts.

## Build

Requires JDK 17+ and the Android SDK (compileSdk 37).

```sh
cd android
./gradlew assembleDebug                 # app/build/outputs/apk/debug/app-debug.apk
./gradlew :core:testDebugUnitTest
```

Gradle produces an unsigned release APK. See [local signing and release instructions](../docs/RELEASING.md).

## Layout

```
core/   The whole app as an Android library: screens, player service, feeds, radio, news, books, watch.
app/    The public app (app.brookstream): core with no add-ons.
```

`core` never refers to any one household's setup. Everything specific to a deployment comes in through
[`Addons`](core/src/main/java/app/brookstream/Addons.kt), which an app sets in its `Application`:

| Hook | What it adds |
|---|---|
| `server: HomeServer?` | Shared show list, listening progress, skip log, ad-free copies, casting to a TV. Default: the Brookstream server set in Settings (`BrookstreamServer`) |
| `mediaServerUrls` | Your own audiobooks, music and video (see the media server API below). Default: the Brookstream server's `/media`, when it has media folders |
| `home: Place?` | Where "Nearby" radio is |
| `canFind` / `Finder` | A sheet for adding media to your server |
| `watchSources` | Extra information and actions on Watch titles |
| `savedChanged`, `SettingsSections`, `watchHint`, … | Small integrations |

## Your own build on top

Keep private integrations out of this repo by building on `core` from your own Gradle project:

```kotlin
// settings.gradle.kts
include(":core")
project(":core").projectDir = file("path/to/brookstream/android/core")
include(":app")
```

```kotlin
// app: an Application that extends BrookstreamApp
class MyApp : BrookstreamApp() {
    override fun addons(): Addons = object : Addons() {
        override val server = MyServer()          // implements HomeServer
        override val mediaServerUrls = listOf("http://192.0.2.10:8000")
    }
}
```

Point your manifest's `android:name` at it. Changes to `core` go upstream as pull requests, and your build picks them up from the checkout.

## Server APIs (for implementers)

**HomeServer**: published files under `file(path)` and small JSON records under `read(key)` and `write(key, …)`.

| Path or key | Contents |
|---|---|
| `podcasts/podcasts.json`, `podcasts/shows/<id>.json` | Show list and episodes (the same format as `core`'s feed parser writes to its cache) |
| `podcasts/adfree/index.json`, `<id>.mp3`, `<id>.extras.json` | Ad-free copies and second-pass chapters and transcripts |
| `watch/watch.json` | The Watch catalogue |
| record `progress` | `{"progress": {episodeId: [t, dur, done, at, showId, clean]}}`: newest entry wins |
| record `skips` | `{"skips": {episodeId: [[from, to, clean, at, showId]]}}` |
| record `adfree-requests` | `{"requests": {episodeId: unixTime}}` |
| record `cast` | What a TV should play next |
| record `subscriptions` | `{"shows": [{id, title, author, feed, art, category}]}`: the shows added on the phone, for servers that follow them (`takesSubscriptions`) |

**Media server** (HTTP, JSON). Links (`url`, `art`) are full URLs.

| Path | Answer |
|---|---|
| `/books.json` | `{"books": [{id, title, author, folder, art, secs, parts: [{title, secs, url}]}]}` |
| `/music/albums?q=` | `{"albums": [{id, name, artist, year, art}]}` |
| `/music/album/<id>`, `/music/shuffle?n=` | `{"tracks": [{id, name, artist, album, albumId, art, secs, url}]}` |
| `/video/library` | `{"items": [{id, type: "movie" or "show", name, year, imdb, overview, art, added, secs, url}]}` |
| `/video/library/<id>` | `{"episodes": [{id, season, episode, name, secs, url}]}` |
| `/watch/search?q=` | `{"titles": [...]}`, each as in `watch.json` |

## Privacy

There's no account, analytics or third-party tracking. The app talks to the feed, radio, news and media hosts you use, and to the servers you configure. Listening history stays on the phone unless you configure a server.
