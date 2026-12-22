# Brookstream

**Your media. Your server. Your rules.**

**[Try the demo](https://brooksr.github.io/brookstream/?demo)**: the browser player with a pretend server, in your browser, nothing to install. Play an episode with its ads cut out and read along with its transcript, then try the LibriVox shelves, live radio, the news and a Watch list (the shows, news and titles from "your server" are fictional).

Brookstream is a self-hosted personal media hub for listening and watching. It covers podcasts without the ads, public-domain audiobooks, live radio, RSS news without an algorithm, and a watch list of what's on your streaming services. It comes as an Android app and a browser player. A server you run at home can do the heavy work ahead of time (ad removal, transcripts, chapters), so your phone doesn't, with local AI models and no need for a paid cloud service.

- **No account, no tracking, no recommendation algorithm.** Your subscriptions, history and progress stay on your devices, or on your own server if you run one.
- **Ads are cut conservatively.** Losing part of the show counts as worse than hearing an ad, and a public benchmark ([`sponsor_eval/`](sponsor_eval/README.md)) holds every detector to that.
- **Works on its own.** The app needs no server to start: subscribe, listen and read straight from the source.

> **Status:** early. The Android app is in daily use by its author and now public. The self-hosted server is new: it syncs your shows and progress, makes ad-free copies, serves your own media and the Watch list, and hosts the browser player. Expect rough edges, and see the [roadmap](ROADMAP.md).

<p>
<img src="docs/screenshots/1-shows.jpg" width="200" alt="Shows: the latest episodes from your shows">
<img src="docs/screenshots/2-episode.jpg" width="200" alt="An episode">
<img src="docs/screenshots/3-books.jpg" width="200" alt="Books: LibriVox shelves and what you're listening to">
<img src="docs/screenshots/4-book.jpg" width="200" alt="An audiobook and its chapters">
<img src="docs/screenshots/5-music.jpg" width="200" alt="Music: radio stations, favorites and recent">
<img src="docs/screenshots/6-news.jpg" width="200" alt="News: your feeds, newest first">
<img src="docs/screenshots/7-watch.jpg" width="200" alt="Watch: what's on your services, with IMDb ratings">
<img src="docs/screenshots/8-title.jpg" width="200" alt="A title: where to watch it">
</p>

The Android app. The browser player has the same tabs and screens.

## What's in it

| | Android app | Browser player |
|---|---|---|
| **Podcasts** | Subscribe from Apple's directory or any RSS/Atom feed, OPML import and export, top charts and "for you" picks, queue, speed, sleep timer, chapters and transcripts; episodes saved for offline (with a server) | Apple's directory and top charts, any feed URL or file, Up next, speed, sleep timer, chapters; your server's shows and progress, and subscribing through it (it reads the feed, and the phone gets the show) |
| **Ad-free listening** | Plays your server's ad-free copy when there is one, with its chapters, summary and transcript; offers to skip likely sponsor reads, and skips the ones the server found behind a record needle's lift and drop (Settings can turn the sound off) | Your server's ad-free copies, with the transcript following along, offered skips and the same needle sound; skip files for local recordings |
| **Audiobooks** | LibriVox's public-domain recordings, ready to play; your own books from your server | The same LibriVox shelves and search, parts in order with your place kept; your server's books |
| **Radio** | Radio Browser, Radio Garden and SomaFM; favorites, nearby stations; relaxing sounds and noise | SomaFM and Radio Browser by genre and search, favorites and recent; any stream link |
| **News** | Your RSS feeds by category, newest first, no ranking | The same; most sites block browsers from reading their feeds, so your server reads those for it |
| **Music** | Your server's albums, shuffle | Your server's albums |
| **Watch** | What's on your streaming services, with IMDb ratings and awards (needs a server with a TMDB key); your own movies and shows from your server | The same list, filters and title pages, and your server's movies and shows played in the page; video links and local files |
| **Elsewhere** | Android Auto, "Play … on Brookstream" through the phone's assistant | Works from disk, no install |

## Get started

### Android

[![GitHub releases](https://img.shields.io/badge/Android-GitHub%20Releases-246747)](https://github.com/brooksr/brookstream/releases)
[![Add to Obtainium](https://img.shields.io/badge/Add%20to-Obtainium-405594)](https://apps.obtainium.imranr.dev/redirect?r=obtainium://app/%7B%22id%22%3A%22app.brookstream%22%2C%22url%22%3A%22https%3A%2F%2Fgithub.com%2Fbrooksr%2Fbrookstream%22%2C%22author%22%3A%22brooksr%22%2C%22name%22%3A%22Brookstream%22%7D)

Android 10 or newer. Once a release is published, download its universal APK or add
`https://github.com/brooksr/brookstream` in Obtainium. If the releases page is empty,
build from source below. [Verify the signing certificate](docs/RELEASING.md) before installing.
Debug builds use a different key. Export your subscriptions before uninstalling one.
Uninstalling clears local data, including playback progress.

Build it with JDK 17+ and the Android SDK:

```sh
git clone https://github.com/brooksr/brookstream.git
cd brookstream/android
./gradlew assembleDebug
adb install app/build/outputs/apk/debug/app-debug.apk
```

Using it:
1. **Shows**: tap **Find** to search for podcasts, or open **Shows → Top charts / For you**. Episodes from everything you follow appear under **Episodes**.
2. **Books**: browse the LibriVox shelves and press play. Parts play in order and the place is kept.
3. **Music**: radio by genre, nearby, SomaFM or **Find** (any station Radio Browser or Radio Garden knows), plus **Relax**.
4. **News**: starter feeds by category; add any site or topic with **Find**.
5. **Settings** (the logo, top left): theme, start tab, skip lengths, when to check for new episodes, **Import / Export OPML** to move your subscriptions from or to another podcast app, and **Server** to connect a Brookstream server.

How the app is built, and how to add your own integrations without forking it: [android/README.md](android/README.md).

### Browser player

```sh
git clone https://github.com/brooksr/brookstream.git
cd brookstream
python3 -m http.server 8765 --bind 127.0.0.1    # or: npm run serve
```

Open <http://127.0.0.1:8765>. A fixed local origin like this keeps your library in one place, because browsers store data per origin. Your Brookstream server also serves the page at its own address, and that copy connects to it on its own; from anywhere else, connect through the menu (⋮ → Connect your server).

Many publishers don't let a browser read their feeds (no CORS header). On its own the page tells you when that happens; connected to your server, the server reads them instead.

| Feature | How |
|---|---|
| Play a local file | **Local media** → choose one or more audio or video files. Additional files join the queue. Files stay on your machine. |
| Play a direct link | Paste an `http(s)` media URL → **Load link**. |
| Subscribe to a podcast | Paste an RSS or Atom feed URL → **Subscribe**. **Refresh** re-reads it on demand. |
| Import a feed file | If a publisher blocks browser requests (CORS), download the XML and use **Import feed**. Enclosure links in the file must be absolute. Re-import the same filename to update the show. |
| Browse | Search **Latest episodes** by show or episode title. Load more results or open a show for its archive. |
| Queue | Press **+** beside an episode to add it to **Up next**. The queue lasts for this tab and advances when playback ends. |
| Search a transcript | Load a timed transcript and choose a matching passage to jump there. This turns off automatic skipping for review. |
| Resume | Positions are saved on pause, every ~10 s of playback and when the page closes. Resume is keyed by media URL. |
| Skip breaks | Load a skip file or timed transcript for the recording that's playing ([format below](#skip-files)). Preview a break or undo a skip while listening. |

Limits: feeds up to 5 MB, the first 300 playable episodes listed in each feed, and `http`/`https` links only (links that embed a username or password are rejected). Seeking and resume depend on the media server supporting range requests.

### Skip files

After a recording starts, choose a JSON file under **Skip file or timed transcript**. Times are seconds from the start of *this exact edit*. A file made for a different version of an episode (dynamically inserted ads, a re-upload) will be wrong, so check the first break before trusting it.

**Known breaks:**

```json
{"skip": [[10, 15]], "maybe": [[30, 38]]}
```

- `skip`: confirmed breaks. These skip automatically only after you tick **Automatically skip confirmed breaks**.
- `maybe`: possible breaks. These only show a **Skip break** button.
- Intervals must lie inside the recording and must not overlap. Invalid files are rejected as a whole.

**Timed transcript** (the browser finds suggestions itself):

```json
{"lines": [[0, "Thanks to our sponsor, Pear Trolley."], [5, "Use code RIDE."], [12, "Back to the interview."]]}
```

Each line is `[start_seconds, text]`, and timestamps must increase. A suggestion needs three things: a sponsor cue, an offer (a code, free trial, checkout discount…) and a return to the show within three minutes. Mentions that look editorial (parody, quoting, "not sponsored", a made-up example) are ignored. Transcript suggestions are always manual. Brookstream doesn't transcribe audio itself: bring captions from the publisher or your own speech-to-text tool.

Loading a different recording clears the skip file and turns automatic skipping off again.

### Self-hosted server

Optional, and it adds the most. It runs as one container (standard-library Python plus ffmpeg) and does these things:
- reads your shows' feeds and keeps progress in step across phones and browsers
- makes ad-free copies with chapters and transcripts: it transcribes each episode (with a speech-to-text server you run, or its own) and a local model reads it through any OpenAI-compatible endpoint (llama.cpp, MLX, LM Studio…), or cautious built-in rules do
- serves your own audiobooks, music, movies and shows from folders
- builds the Watch list from your TMDB key
- hosts the browser player at its own address
- backs itself up every night

```sh
echo "BROOKSTREAM_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')" > .env
docker compose up -d
```

Then, in the app, open **Settings → Server**, enter `http://<server address>:8790` and the token. In a browser, open that address. Settings (the model, media folders, TMDB key), how the ad-free pass decides what to cut, and the API: [server/README.md](server/README.md).

## Listening statistics on Android

Open **Settings → Listening statistics** for time by library, recent activity, top shows, books,
artists and radio stations. Choose today, the last 7 or 30 days, the current year or all recorded time.
Recording starts with playback on this device. It excludes pauses, buffering and private previews.
Existing resume positions are not counted as past listening.

Estimated ad savings use the original duration of cuts reached in an ad-free copy and sponsor
skips triggered by the player or the Skip sponsor button. Ordinary seeks earn no credit.
Speed savings measure the extra audio covered above 1×. These figures describe playback,
including audio that continues while you sleep.

Daily totals and display names stay on the device, outside Android backup and server sync.
Recording is on by default. Turn off **Record listening** to pause it or use **Clear all statistics**
to erase totals without changing your queue or playback positions.

## Podcast Studio (optional add-on)

With a paired Studio provider, open **Shows → Studio** to create a private podcast. Choose a show
profile, writing model, one or two voices, a music bed, length and schedule. Save the show and use
**Generate cover** for artwork. Title suggestions and description edits are optional.

Studio shows are listed with your other shows under **My Podcast**, and play, resume and appear in Episodes like any
podcast. A Studio show's page adds **Add episode**, **Edit show** and **New cover**; each episode page adds **Edit**.
**Add episode** accepts a title, description, outline or script (news and book club episodes need none). **Expand**
asks the writer to fill gaps. **Verbatim** uses your script directly. For two speakers, start turns with `A:` and `B:`;
a line starting `##` is a chapter title, timed when the episode is recorded. The script is the episode's transcript.
Editing keeps the episode ID. You can leave the page while the provider renders.

**Music** plays a soundscape under the whole episode: Dusk, Tide, Felt piano, Rain, Ocean, Stream, Night, Fireside or
Brown noise, at a low, medium or high level, and an episode can use a different one from its show. **Intro and outro
jingle** gives each show its own short tune (3 to 10 seconds). **New tune** picks another, and **Hear the music and
jingle** plays your choices before you save.

**Reading notes** in square brackets direct the voice and are never read aloud or shown in the transcript: `[pause 4s]`,
`[long pause]`, `[softly]`, `[slowly]`, `[warmly]`, `[brightly]`, `[normal]`. A note lasts to the end of its line; on a line
of its own, it applies to the next one. Every voice follows them as pace, loudness and rests. A voice that can
act performs the note itself, so `[sighs]`, `[chuckles]` or `[with quiet wonder]` work too.

Studio requires [a configured provider](server/README.md#optional-podcast-studio). The standard APK
has no provider. The provider stores show settings, scripts and media. The app caches private media
for playback. If paired for Book Club, **Share audiobook passages** separately sends recent ranges
and available text to that provider while listening statistics are enabled; **Send this week's listening** sends
the past week's, from saved positions, only when tapped. Review search is optional
and can send the book title to search services.

## Privacy

- **Android app:** no account, analytics or third-party tracking. It talks only to the feed, directory, radio and news hosts you use, and to a server you configure. Listening history stays on the phone unless you set up a server. The server token is kept encrypted with a key in the Android Keystore.
- **Server:**
  - Your progress and subscriptions stay in its data folder.
  - It contacts only these: the feed and artwork hosts of the shows you follow (and the YouTube channel feeds of shows you list with one), TMDB, IMDb's ratings file, the Oscars list on GitHub and Wikidata (for the Watch list, if you give it a TMDB key), and the model and speech-to-text endpoints you configure.
- **Browser player:**
  - There is no backend, no analytics and no third-party script. The page talks only to the feed and media hosts you choose.
  - Feed requests are sent without cookies and without a referrer.
  - Your shows, places, favorite stations, news sources and Watch list are stored in this browser's `localStorage` under `brookstream.*` keys. Private or tokenized feed URLs are stored there too, so avoid adding them on shared devices.
  - Searching asks Apple's podcast directory, the Internet Archive (LibriVox) or Radio Browser, as the app does.
  - Local files are played through a temporary object URL and never uploaded.
- **Ad-free copies** are made for you on your own server and never redistributed.

## Project layout

```
android/            The Android app: core/ (the whole app, as a library) and app/ (the public build)
server/             The self-hosted server (Python, standard library only); compose.yaml runs it
index.html          Browser player: the page and its styles
app.js              Browser player: the app's tabs and screens, the player, and your server when connected
feeds.js            Browser player: podcast and news feeds, and the server's episode ids
docs/screenshots/   The README's screenshots
demo.js, demo/      The demo (index.html?demo): a pretend server from static files; demo/make.py makes them
ranges.js           Skip-file validation and the skip decision (pure, tested)
detector.js         Conservative transcript-based sponsor suggestions (pure, tested)
*.test.js           Node test runner tests
sponsor_eval/       Offline benchmark: fictional clips and full episodes, scorer, model runner (bench.py)
ROADMAP.md          What's done and what's next
```

## Testing

```sh
npm test                                   # Node 18+ and Python 3.9+, nothing to install
npm run bench                              # score detector.js on the sponsor_eval cases
cd server && python3 -B -m unittest discover -s tests -t .
cd android && ./gradlew :core:testDebugUnitTest :app:assembleDebug
```

CI runs all of these on every push and pull request. It fails if the built-in detector would skip any program audio.

## Bring your own detector

The benchmark doesn't care how you detect ads. Export the unlabeled inputs, run your detector, and score its predictions:

```sh
python3 sponsor_eval/score.py --inputs > inputs.json
# your detector reads inputs.json and writes {"clip-01": [[start, end], ...], ...}
python3 sponsor_eval/score.py predictions.json
```

The headline number is `content_lost_s`, the seconds of real show you would have skipped. See [`sponsor_eval/README.md`](sponsor_eval/README.md) for the scoring rules.

## Models we've tested

The server's ad pass works with any OpenAI-compatible model. Here's how some local ones did on the [benchmark](sponsor_eval/README.md), through the server's own prompt, parser, safety rules and 20-minute windows, with a 12,000-token reply limit. Every episode is fictional. Each model saw each case once, so a one-case difference isn't meaningful.

| Model | Ran on | Short clips | Full episodes (up to 3 h 18 min) | Fake-ad traps | Ads left in | Show cut | Total time |
|---|---|---:|---:|---:|---:|---:|---:|
| **Qwen4-35B-A3B, Q8, thinking on, current prompt** | Splash 1.8.2, M5 Pro 64 GB | 6/8 | 10/10 | 5/5 | 8 s | 44 s | 13 min |
| Qwen4-35B-A3B, Q8 (Unsloth UD-Q8_K_XL), thinking on | Splash 1.8.2, M5 Pro 64 GB | 5/8 | 10/10 | 4/5 | 8 s | 87 s | 7 min |
| Qwen4-35B-A3B, Q4 (Unsloth UD-Q4_K_XL), thinking on | llama.cpp, M1 Pro 32 GB | 6/8 | 10/10 | 5/5 | 5 s | 38 s | 77 min |
| Muse Glimmer 1.5 30B, INT4, xhigh reasoning | muse-inference (Metal), M5 Pro 64 GB | 7/8 | 8/10 | 4/5 | 18 s | 42 s | 62 min |
| Nemotron Labs Cascade 3 30B-A3B, MLX 8-bit, thinking on | mlx_lm, M5 Pro 64 GB | 6/8 | 2/10 | 0/5 | 234 s | 297 s | 71 min |
| No model: the built-in rules | anything | 8/8 | 1/10 | 1/5 | 1,289 s | 0 s | instant |

An episode passes when fewer than 5 seconds of ads are left in and fewer than 3 seconds of the show are cut. Tested December 2026. The first row is the current prompt (December 20: it also asks for chapter points, advertiser names and the feed description with its ads taken out, and for only main topic changes in each window of a long episode); the others ran the December 19 prompt. Raw results are in [`sponsor_eval/results/`](sponsor_eval/results/).

- **Qwen4-35B-A3B is the one to use.** Both builds found every ad in all ten full episodes, including the three-hour one. With the current prompt it also left every fake ad in, and cut half as much of the show; writing chapter points makes it slower. The 8-bit build on Splash was by far the fastest, and the 4-bit build on a 32 GB M1 laptop did just as well, only slower. Its misses were the short clips where a host reads a fake ad as part of the show (a parody, an editing exercise, an expired sponsor), and a 1958 radio commercial played for discussion.
- **Glimmer 1.5** was the best at telling fake ads from real ones in the short clips. It left a few seconds at the edges of some breaks, which is why it missed two full episodes.
- **Cascade 3** often thought past the 12,000-token limit without answering. It also cut fake ads and parts of the show. It isn't recommended for this job.
- **The built-in rules** never cut the show, but they only catch classic reads that say "brought to you by", give a code and then say "back to the show".
- **Chapters** land within 20 seconds of a real topic change about 90% of the time with Qwen4 and Glimmer.

To add a model, run `python3 sponsor_eval/bench.py --url … --model … --label …` and open a pull request with its results file.

## Contributing

Contributions are welcome. The most useful right now are:

- **The ad-free pass:** results with different local models on the [benchmark](sponsor_eval/README.md), and prompts that lose less show
- **The server:** media library edge cases (odd folder layouts, tags), more streaming services and regions
- **Benchmark cases**, especially tricky negatives (a host criticizing an advertiser, a parody ad)
- **Android:** accessibility, tablets, bugs with feeds that don't parse
- **Feed and station compatibility fixes**, in either player

Read [CONTRIBUTING.md](CONTRIBUTING.md) first. In short: use fictional data only, keep anything specific to one household out of the shared code (Android has `Addons` hooks for that), and never make skipping more aggressive without a test case showing it's safe. Brookstream plays media from legitimate sources: features that find or download copyrighted media from unauthorized sources won't be accepted.

Found a bug or have an idea? Open an issue with a minimal fictional example (a tiny feed, a three-line transcript).

## Maintenance and support

I use Brookstream myself and work on it in my spare time. Releases, fixes and replies
depend on my availability. There is no guaranteed schedule, support period, security
response time or commitment to continued development. Issues and contributions are welcome.

You manage your installation, backups, server security and use of third-party services.
The app contacts the feeds, directories and media services you use. Their own policies apply.

## License

Copyright © 2026 Brookstream contributors. As of December 21, 2026, Brookstream is
licensed under the [GNU General Public License version 3 only](LICENSE) (GPL-3.0-only),
without warranty to the extent permitted by law. Earlier [MIT](docs/MIT.txt) grants remain
valid. Third-party components retain their own licenses. See [Android source and build details](docs/RELEASING.md).
