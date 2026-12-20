# Brookstream server

The self-hosted half of Brookstream. One container, and everything except the core is optional:

| | Needs |
|---|---|
| **Feeds and sync.** Reads your shows' feeds on a schedule, so the phone gets one compact list, and keeps listening progress in step across phones and browsers. | Nothing |
| **Ad-free copies.** Cuts the ads out of episodes, with chapters, a summary and a searchable transcript from the same pass. | ffmpeg (in the image). For better results: a language model and a speech-to-text server you run |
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
| `BROOKSTREAM_WHISPER_URL` | none | An OpenAI-compatible speech-to-text endpoint (`/audio/transcriptions`), such as whisper.cpp's server or speaches. It's for shows that don't publish transcripts. |
| `BROOKSTREAM_WHISPER_MODEL`, `BROOKSTREAM_WHISPER_KEY` | `whisper-1` | |
| `BROOKSTREAM_ADFREE_AHEAD` | `1` | The newest episodes per show to process before anyone plays them (`0`: only what's played or queued) |
| **Your own media** | | |
| `BOOKS_DIR`, `MUSIC_DIR`, `MOVIES_DIR`, `SHOWS_DIR` | `./media/…` | The folders on your machine that `compose.yaml` mounts, read-only |
| **The Watch list** | | |
| `BROOKSTREAM_TMDB_KEY` | none | A [TMDB API key](https://www.themoviedb.org/settings/api) (v3 key or v4 read token) |
| `BROOKSTREAM_WATCH_REGION` | `US` | Where you watch, as a country code |
| `BROOKSTREAM_WATCH_SERVICES` | all | Which you have, comma-separated: `netflix, prime, disney, hulu, max, paramount, apple, peacock, tubi, pluto, youtube` |
| **Backups** | | |
| `BROOKSTREAM_BACKUP_KEEP` | `7` | Nightly copies kept in `data/backups/` |

When running from Python, the media folders are `BROOKSTREAM_BOOKS`, `BROOKSTREAM_MUSIC`, `BROOKSTREAM_MOVIES` and `BROOKSTREAM_SHOWS`. Also available: `BROOKSTREAM_DATA`, `BROOKSTREAM_PORT` (8790), and `BROOKSTREAM_WEB` (the browser player's folder; the repository root by default).

You can also list shows by hand in `data/shows.json`, for example to follow a show that no phone has subscribed to:

```json
{"shows": [{"feed": "https://example.com/feed.xml", "category": "Science"}]}
```

## How ad-free copies are made

Episodes are taken in this order: ones being played, then ones the app asked for (anything played or queued on the phone), then the newest episode of each show.

1. **Transcript:** the publisher's own, when the feed links one (Podcasting 2.0 `podcast:transcript`). Otherwise it comes from your speech-to-text server, sent in 30-minute pieces. If neither is available, the episode is left as it is.
2. **Finding the ads:** your model reads the numbered transcript and returns:
   - the ads: host-read sponsor spots, inserted ads and network promos, each with how sure it is
   - chapters, each with a few points on what's said
   - a summary
   - the feed's episode description with its sponsor lists, offer codes and ad notices taken out

   Episodes longer than 20 minutes are read in overlapping 20-minute windows, then merged. The overlap is longer than any ad, so every ad is seen whole at least once, and a three-hour episode needs no more model memory than a short one.

   Without a model, the same cautious rules as the browser player are used. A sponsor read is only marked when it has a cue ("brought to you by"), an offer ("use code") and a return to the show.
3. **Safety:** losing part of the show is worse than hearing an ad.
   - Only spans of 8 seconds to 5 minutes count.
   - Ads the model is unsure of aren't cut. The app offers them as a "Skip" button instead.
   - If the cuts would remove more than a third of an episode, nothing is cut.
4. **Cutting:** ffmpeg writes `podcasts/adfree/<id>.mp3`, its chapters, transcript and summary (`<id>.extras.json`), and the index the app reads. The app plays the copy when there is one. Its transcript and chapters follow the copy's time.

How well a model finds ads can be measured with the [sponsor benchmark](../sponsor_eval/README.md). The built-in rules are its baseline. Copies stay on your server; nothing is redistributed.

### Using the reader from your own code

Everything in step 2 is `brookstream_server.adfree.read_episode(cfg, lines, total, ask=None, description=None)`.
`lines` is a timed transcript, `[(start_seconds, text)]`. Pass your own `ask(system, user) -> reply text` to reach a model some other way: a machine you wake first, a queue, or a fallback chain. The prompt, the windows, how replies become times and `plan()`'s safety rules then stay the same as the server's, and the benchmark in [`sponsor_eval`](../sponsor_eval) measures them.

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
public/watch/watch.json    the Watch list
backups/                   nightly copies
cache/, media-cache.json, media-art/   made again when deleted
```

## API

| Request | |
|---|---|
| `GET /api/ping` | `{"name": "brookstream", "version", "features"}`, no token needed. Features: `records`, `podcasts`, `subscriptions`, `backup`, and when set up `adfree`, `media`, `watch`, `web` |
| `GET /api/records/<key>` | `{"data": {...}, "summary", "at"}`, or 404 when there's none yet |
| `PUT /api/records/<key>` | Body `{"data": {...}, "summary": "..."}` |
| `POST /api/refresh` | Read the feeds and rescan the media folders now |
| `GET /api/backup` | The state as `.tar.gz` |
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
