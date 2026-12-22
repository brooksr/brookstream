# Brookstream server

The self-hosted half of Brookstream. One container, and everything except the core is optional:

| | Needs |
|---|---|
| **Feeds and sync.** Reads your shows' feeds on a schedule, so the phone gets one compact list, and keeps listening progress in step across phones and browsers. | Nothing |
| **Ad-free copies.** Cuts the ads out of episodes, with chapters, a summary and a searchable transcript from the same pass. | ffmpeg (in the image), speech-to-text (a server you run, or the built-in one) and, for good results, a language model |
| **Your own media.** Audiobooks, music, movies and shows from folders on the server, in the app's Books, Music and Watch tabs. | Folders |
| **The Watch list.** What's on the streaming services you pay for. | A free TMDB API key |
| **The browser player.** The same library, ad-free copies and progress on a laptop or TV browser, at the server's address. | Nothing |
| **Backups.** Nightly copies of the state, one-click download, restore. | Nothing |

It's standard-library Python, with no packages and no database. Everything lives in one data folder.

## Run it

With Docker, from the repository root:

```sh
echo "BROOKSTREAM_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')" > .env
docker compose up -d
```

Then:

- **Phone:** in **Settings → Server**, enter `http://<the server's address>:8790` and the token, then tap **Save and check**. The shows you follow on the phone go to the server, and its features appear in the app.
- **Browser:** open `http://<the server's address>:8790/` and enter the token once.

You can also run it straight from Python 3.9 or later. Install ffmpeg for ad-free copies and media durations.

```sh
cd server
BROOKSTREAM_TOKEN=your-token python3 -m brookstream_server --data ./data
```

## Settings

Put these in `.env` beside `compose.yaml`, or in the environment.

| Variable | Default | |
|---|---|---|
| `BROOKSTREAM_TOKEN` | none | Needed for every `/api/` call except ping. Set one. |
| `BROOKSTREAM_REFRESH_MINUTES` | `30` | How often the feeds are read and media folders rescanned |
| **Ad-free copies** | | |
| `BROOKSTREAM_ADFREE` | `on` | `off` to turn the pass off |
| `BROOKSTREAM_LLM_URL` | none | An OpenAI-compatible endpoint, for example `http://host.docker.internal:8080/v1` (llama.cpp's `llama-server`, `mlx_lm.server`, LM Studio, vLLM, or a hosted service) |
| `BROOKSTREAM_LLM_MODEL`, `BROOKSTREAM_LLM_KEY` | none | Its model name and key, if it needs them |
| `BROOKSTREAM_LLM_MAX_TOKENS` | `12000` | The reply's limit (models that think first need room) |
| `BROOKSTREAM_LLM_CHUNK_MINUTES` | `20` | Minutes of transcript per model request. Longer episodes are read in windows that overlap by 6 minutes, so a three-hour show needs no more memory than a short one |
| `BROOKSTREAM_WHISPER_URL` | none | An OpenAI-compatible speech-to-text endpoint (`/audio/transcriptions`), such as whisper.cpp's server or speaches, or `local` for the built-in faster-whisper (`pip install faster-whisper "av<19"`; on the CPU, about 7x real time on a 4-core laptop with `small.en`) |
| `BROOKSTREAM_WHISPER_MODEL`, `BROOKSTREAM_WHISPER_KEY` | `whisper-1` (`small.en` for `local`) | |
| `BROOKSTREAM_ADFREE_AHEAD` | `1` | The newest episodes per show (from the last 3 days) to process before anyone plays them (`0`: only what's played or queued) |
| `BROOKSTREAM_ADFREE_AHEAD_SHOWS` | `all` | `listened`: only for the shows you listen to (2 or more episodes heard in 60 days) |
| `BROOKSTREAM_ADFREE_HOURS` | any time | Hours for that ahead-of-time work, such as `3-6`, while the model's machine is otherwise idle. What's played or queued is always done at once |
| `BROOKSTREAM_ADFREE_KEEP` | `150` | Ad-free copies kept (newest first). Copies of episodes finished 3 days ago go anyway |
| **Your own media** | | |
| `BOOKS_DIR`, `MUSIC_DIR`, `MOVIES_DIR`, `SHOWS_DIR` | `./media/…` | The folders on your machine that `compose.yaml` mounts, read-only |
| **The Watch list** | | |
| `BROOKSTREAM_TMDB_KEY` | none | A [TMDB API key](https://www.themoviedb.org/settings/api) (v3 key or v4 read token) |
| `BROOKSTREAM_WATCH_REGION` | `US` | Where you watch, as a country code |
| `BROOKSTREAM_WATCH_SERVICES` | all | Which you have, comma-separated: `netflix, prime, disney, hulu, max, paramount, apple, peacock, tubi, pluto, youtube` |
| `BROOKSTREAM_WATCH_PAGES` | `25` | Pages of 20 titles per service, most popular first. `500` lists everything with 50+ votes (slow the first time) |
| `BROOKSTREAM_WATCH_IMDB` | `on` | IMDb ratings, from IMDb's free [ratings dataset](https://developer.imdb.com/non-commercial-datasets/) (personal, non-commercial use) |
| `BROOKSTREAM_WATCH_AWARDS` | `on` | Awards: the Oscars ([DLu/oscar_data](https://github.com/DLu/oscar_data)) and Wikidata's Golden Globes, BAFTAs, Emmys and festival prizes. `oscars` for those alone, `off` for none |
| **Add-ons** | | |
| `BROOKSTREAM_ADDONS` | none | `module:Class`, your own [add-ons](#add-ons) |
| **Backups** | | |
| `BROOKSTREAM_BACKUP_KEEP` | `7` | Nightly copies kept in `data/backups/` |

When running from Python, the media folders are `BROOKSTREAM_BOOKS`, `BROOKSTREAM_MUSIC`, `BROOKSTREAM_MOVIES` and `BROOKSTREAM_SHOWS`. Also available: `BROOKSTREAM_DATA`, `BROOKSTREAM_PORT` (8790), and `BROOKSTREAM_WEB` (the browser player's folder; the repository root by default).

The browser player, connected to the server, subscribes through it: those shows are kept in the record `subscriptions-browser` (the phone writes its whole list to `subscriptions`, so each keeps its own). You can also list shows by hand in `data/shows.json`, for example to follow a show that no phone has subscribed to. `"id3chapters": true` marks a show whose chapters are only in the audio's ID3 tags, so the app reads them from there. A show with a YouTube channel gets a Watch button on the episodes that have a video (matched by title and date); with `"only": true`, its other videos are listed too.

```json
{"shows": [{"feed": "https://example.com/feed.xml", "category": "Science"},
           {"feed": "https://example.com/other.xml", "youtube": {"channel": "UC0123456789abcdefghijkl", "only": false}}]}
```

## How ad-free copies are made

Episodes are taken in this order: ones being played, then ones the app asked for (anything played or queued on the phone), then the newest episode of each show (in `BROOKSTREAM_ADFREE_HOURS`, if set).

1. **Transcript:** the downloaded audio is transcribed, by your speech-to-text server (in 30-minute pieces) or the built-in one (in 10-minute pieces). Whisper's phrases are joined into sentences that keep their exact start times, so an ad ends where the next sentence starts. The transcript is kept until the episode is done, so a model that fails doesn't mean transcribing again.

   The audio is transcribed even when the publisher has a transcript: ads inserted into the download aren't in it, and its times then run behind the audio, minutes behind by the end of an episode with several breaks. A publisher's transcript is used only when there's no speech-to-text, and only when it ends with the audio. Otherwise the episode is left as it is.
2. **Finding the ads:** your model reads the numbered transcript and returns:
   - the ads: host-read sponsor spots, inserted ads and network promos, each with how sure it is
   - chapters, each with a few points on what's said
   - a summary
   - the feed's episode description with its sponsor lists, offer codes and ad notices taken out

   Episodes longer than 20 minutes are read in overlapping 20-minute windows, then merged. The overlap is longer than any ad, so every ad is seen whole at least once, and a three-hour episode needs no more model memory than a short one.

   Without a model, the same cautious rules as the browser player are used. A sponsor read is only marked when it has a cue ("brought to you by"), an offer ("use code") and a return to the show.
3. **Safety:** losing part of the show is worse than hearing an ad.
   - An ad must be 8 seconds to 5 minutes long. Ads back to back are one break, which can run to 15 minutes.
   - Ads the model is unsure of aren't cut. The app offers them as a "Skip" button instead. A break is as sure as its ads are on average (by length), so one charity appeal the model wasn't sure of doesn't leave a whole break of sure sponsors in.
   - If the cuts would remove more than a third of an episode, nothing is cut.
4. **Cutting:** ffmpeg writes `podcasts/adfree/<id>.mp3`, its chapters, transcript and summary (`<id>.extras.json`), and the index the app reads. The app plays the copy when there is one. Its transcript and chapters follow the copy's time.

How well a model finds ads can be measured with the [sponsor benchmark](../sponsor_eval/README.md). The built-in rules are its baseline. Copies stay on your server; nothing is redistributed.

If no model or speech-to-text answers right now (an [add-on](#add-ons) says `Later`), the episode waits half an hour (5 minutes if it's playing) without counting as a failed try. Each episode done, waited or failed is a line in `data/adfree-log.jsonl`, with how long each step took.

### Using the reader from your own code

Everything in step 2 is `brookstream_server.adfree.read_episode(cfg, lines, total, ask=None, description=None)`.
`lines` is a timed transcript, `[(start_seconds, text)]`. Pass your own `ask(system, user) -> reply text` to reach a model some other way: a machine you wake first, a queue, or a fallback chain. The prompt, the windows, how replies become times and `plan()`'s safety rules then stay the same as the server's, and the benchmark in [`sponsor_eval`](../sponsor_eval) measures them.

## Add-ons

A setup can add to the server without changing it, as the app's `Addons` do on the phone. Subclass `brookstream_server.addons.Addons` in a module in the data folder's `addons/` (or anywhere on the Python path) and name it in `BROOKSTREAM_ADDONS=module:Class`, or pass it to `Server(..., addons=...)`. Every method's default does nothing:

| Method | |
|---|---|
| `transcribe(ep, path, total, urgent)` | Speech-to-text your own way: `[(start, end, text)]`, or `None` for the configured one. `urgent`: it's playing |
| `ask(ep, urgent)` | A function `ask(system, user) -> reply` for reaching a model your own way: a machine you wake first, or a fallback chain |
| `record(key)` | Records the apps keep somewhere else (`progress`, `adfree-requests`), as `{"data": {...}}` |
| `episodes(show, eps, out)` | A show's episodes as read from its feed, before they're written: add fields or files of your own |
| `found(ep, entry, extras, read)` | After an episode is done |

`transcribe` and `ask` can raise `addons.Later` when nothing can do the work now. How episodes are done stays the server's: the [benchmark](../sponsor_eval) measures it whatever the add-ons.

## Your own media

```
books/   Jane Author - A Long Walk/01.mp3, 02.mp3, cover.jpg     one folder per book (or one .m4b per book)
music/   The Pears/First Album/01 Song.mp3, cover.jpg            albums from the files' tags, else the folders
movies/  Trolley Days (2019)/Trolley Days (2019).mp4             a file or a folder per movie
shows/   Garden Hour/Season 1/Garden Hour S01E01.mp4             a folder per show; S01E01 or 1x01 names
```

- **Watch list matching:** an IMDb id in a name (`[tt1234567]`) matches a title to the Watch list. With a TMDB key, titles without one are looked up by name and year, which also gives posters and plots.
- **Cover art:** a `cover`, `folder` or `poster` image beside the files, else art embedded in the audio.

## Backups

A copy of the state is written to `data/backups/` every night. It covers:
- progress and other records
- subscriptions and `shows.json`
- the ad-free index, chapters and transcripts

The audio, artwork and caches aren't backed up: they're made again.

```sh
curl -H "Authorization: Bearer $TOKEN" http://server:8790/api/backup -o brookstream.tar.gz      # download one now
docker compose run --rm brookstream python -m brookstream_server restore /data/backups/brookstream-20270101.tar.gz
```

Restoring only takes the kinds of files a backup holds, and never writes outside the data folder.

## What's in the data folder

```
shows.json                 optional: shows you list by hand
records/<key>.json         progress, skips, subscriptions… (what the apps write)
public/podcasts/           podcasts.json, shows/<id>.json, art/, adfree/ (served at /files/podcasts/)
public/watch/watch.json    the Watch list (and watch.json.gz, sent to clients that take gzip)
adfree-state.json, adfree-log.jsonl    the ad-free pass's tries and what each episode took
backups/                   nightly copies
cache/, media-cache.json, media-art/   made again when deleted (cache/adfree-words: transcripts not yet used)
```

## API

| Request | |
|---|---|
| `GET /api/ping` | `{"name": "brookstream", "version", "features"}`, no token needed. Features: `records`, `podcasts`, `subscriptions`, `backup`, `fetch`, and when set up `adfree`, `media`, `watch`, `web` |
| `GET /api/records/<key>` | `{"data": {...}, "summary", "at"}`, or 404 when there's none yet |
| `PUT /api/records/<key>` | Body `{"data": {...}, "summary": "..."}` |
| `POST /api/refresh` | Read the feeds and rescan the media folders now |
| `GET /api/backup` | The state as `.tar.gz` |
| `GET /api/fetch?url=` | A feed or directory page the browser player can't read itself (the publisher sends no CORS header): public http(s) addresses only, never one on your network, even after a redirect; text, XML or JSON, up to 20 MB |
| `GET /files/<path>` | Published files, with byte ranges |
| `GET /media/books.json`, `/media/music/albums?q=`, `/media/music/album/<id>`, `/media/music/shuffle?n=`, `/media/video/library`, `/media/video/library/<id>`, `/media/watch/search?q=` | Your media, in the formats in [android/README.md](../android/README.md#server-apis-for-implementers) |
| `GET /` | The browser player |

There are also command-line tasks: `python -m brookstream_server --data DIR backup FILE | restore FILE | adfree EPISODE_ID | watch`.

## Security

- **Network:** use a token, and keep the server on your home network or behind a VPN (WireGuard, Tailscale). It speaks plain HTTP. If it must be reachable from outside, put a reverse proxy with TLS in front of it.
- **Open paths:** `/files/` and `/media/` are readable without the token, so the phone's player and image loader can use the links directly. They hold show lists, cover art and media, never your progress.

## Development

```sh
cd server
python3 -B -m unittest discover -s tests -t .
```

Tests use fictional feeds and media, fake TMDB answers and a fake model, and never touch the network. The tests that cut audio need ffmpeg and skip without it.

*This product uses the TMDB API but is not endorsed or certified by TMDB.*

## Optional Podcast Studio

Studio is a separate, single-owner service. The normal server does not start it.
A provider supplies models, named voices, writing, covers, current news, audiobook passages,
optional reviews and rendering. See `tests/test_studio.py` for a minimal test provider.
The optional `studio_audio.render` mixer expects NumPy, FFmpeg and a provider whose `speak(voice, text, speed)` returns
24 kHz mono float samples. It records passages of up to `provider.passage` letters (320) in one take, sets the pauses
the voice left between sentences, removes each take's hiss, matches loudness, and runs one unbroken room tone and
soundscape underneath. The soundscapes and jingles are synthesized (`studio_sound.py`), so there is nothing to license.
Name the voices that perform written direction in `provider.directed`: their reading notes stay in the text, as in
`[whispers] Come and see.`; for the others, notes become pace and loudness and never reach `speak`.
A provider's `sample(show, path)` (`studio_audio.sample`) serves the app's music preview. A provider with its own
`render` gets the script's `[reading notes]` in the text: use `studio.reading` or `studio.unnoted` on each line.

Create one `Studio(private_directory, provider)` per owner. Call `schedule` once a minute with a
timezone-aware local datetime. Run `studio_http.server((private_ip, port), studio, token, cert, key)`
with a dedicated random token and TLS certificate. Pair through Android's `Addons.studio(context)`
using the HTTPS endpoint, token and trusted certificate. Keep credentials out of the APK and feeds.
Every request needs bearer authentication, including audio enclosures and `/feed/<show-id>.xml`.
The token grants editing rights. Do not share it or expose the service publicly.

Use a private storage location for source material, generated assets and voice caches. Daily and
weekly jobs use the server's local calendar. Schedule changes affect future jobs. Book Club samples
the past seven days and skips empty weeks. Text timings may be estimates. External review retrieval
should be opt-in and restricted to the title.
