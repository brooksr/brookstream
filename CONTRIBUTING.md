# Contributing to Brookstream

Thanks for helping. Brookstream is small on purpose, and these notes keep it that way.

## Ground rules

1. **No real listening data.** Don't commit recordings, real transcripts, private or tokenized feed URLs, listening history, or screenshots that show any of them. Benchmark cases must be original fictional text. Inventing sponsor names is encouraged. `.gitignore` already blocks common media and caption files.
2. **Losing the show is worse than hearing an ad.** A change that raises recall but skips even one second of program audio on the benchmark won't be merged. New automatic behavior must stay opt-in for each recording.
3. **Legitimate sources only.** Brookstream plays what publishers offer, public-domain collections, and media you own. Features that search for or download copyrighted media from unauthorized sources (torrent indexes and the like) won't be merged.
4. **Nothing specific to one household in shared code.** No home addresses, server names, family members or personal feeds. In the Android app, deployment-specific features go behind the [`Addons`](android/core/src/main/java/app/brookstream/Addons.kt) hooks: add a generic hook (one that does nothing by default) and keep your integration in your own build.
5. **Keep logic pure and testable.** Put decision logic in code that doesn't touch the UI (`ranges.js`, `detector.js`, `Repo` parsing) and cover it with tests.
6. **The browser player stays build-free.** It's plain HTML and JavaScript that works when opened from disk, and its tests use only the Node test runner and the Python standard library.

## Development

### Browser player and benchmark

```sh
python3 -m http.server 8765 --bind 127.0.0.1   # then open http://127.0.0.1:8765
npm test
npm run bench
```

For UI changes, check at least: subscribe (RSS and Atom), import a feed file, refresh, remove, resume after reload, a direct link, a local file, a skip file with auto-skip on and off, and a timed transcript.

### Android app

Requires JDK 17+ and the Android SDK (compileSdk 37).

```sh
cd android
./gradlew :core:testDebugUnitTest :app:assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

- `core/` is the whole app, as a library; `app/` is the public build. Most changes belong in `core`.
- Kotlin with Jetpack Compose and Media3. Prefer the platform and AndroidX over new libraries, and add no proprietary SDKs (no Google Play Services, analytics or ads): the app should stay buildable for F-Droid.
- For UI changes, check at least: subscribe from Find and from a feed URL, play and resume an episode, the queue, a LibriVox book, a radio station and its sleep timer, News refresh, rotating the phone, and Android Auto if you touched the player service (the Desktop Head Unit works).
- Use the app without any server configured: everything outside Watch has to work standalone.

### Server

Python 3.9+, standard library only (keep it that way: the container adds only ffmpeg). Each feature is a module: `catalog.py` (feeds), `adfree.py`, `media.py`, `watch.py`, `backup.py`, wired together in `app.py`. Anything that needs an outside service (a model, TMDB) must be optional and off without its setting.

```sh
cd server
python3 -B -m unittest discover -s tests -t .
BROOKSTREAM_TOKEN=dev python3 -m brookstream_server --data /tmp/bs-data     # then point the app at it
```

Tests must not use the network: pass a fake fetcher, opener or model, as `tests/test_server.py` and `tests/test_features.py` do. Changes to what the ad-free pass cuts need a test showing they're safe, like `PlanTest`.

## Adding a benchmark case

Cases live in [`sponsor_eval/cases.json`](sponsor_eval/cases.json):

```json
{"id": "clip-09", "duration": 40, "lines": [[0, "..."], [6, "..."]], "expected": [[6, 20]]}
```

- `id`: opaque and unique, so the label isn't hinted.
- `lines`: `[start_seconds, text]` with increasing timestamps below `duration`.
- `expected`: paid ranges, from the first paid line up to the line where the show resumes. Use `[]` for a clip with no ad. Negative examples (a mention that isn't an ad) are especially valuable.
- If a boundary is debatable, explain it in the pull request.

Wanted cases: two sponsors back to back, an interrupted host read, a host criticizing an advertiser, a misspelled brand, a non-English read, and a sponsor read with no discount code.

After adding a case, run `npm test` and `npm run bench`. If `detector.js` now gets the case wrong, the pull request can either improve the detector or add the case and document the miss, as long as no program audio is lost.

## Pull requests

- Keep each one focused, with a sentence on what changed and why.
- Include tests for behavior changes.
- Report bugs with fictional, minimal inputs, such as a three-line transcript or a tiny feed.
