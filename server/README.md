# Brookstream server

A small self-hosted server for the Brookstream app. It reads your podcasts' feeds on a schedule, so the phone gets one compact list instead of fetching every feed. It also keeps listening progress in step across your devices.

Python standard library only: no packages, no database. Data lives in one folder.

> **Version 0.1.** Feeds, sync and files work. The ad-free pass, your own media library and the Watch catalogue are next ([roadmap](../ROADMAP.md)).

## Run it

With Docker, from the repository root:

```sh
echo "BROOKSTREAM_TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')" > .env
docker compose up -d
```

Or straight from Python 3.9+:

```sh
cd server
BROOKSTREAM_TOKEN=your-token python3 -m brookstream_server --data ./data
```

Then, in the app: **Settings → Server**, enter `http://<the server's address>:8790` and the token, and tap **Save and check**. The shows you follow on the phone are sent to the server and appear in its list after the next refresh, within seconds.

## Settings

| Environment variable | Default | |
|---|---|---|
| `BROOKSTREAM_TOKEN` | none | Needed for every `/api/` call except ping. Set one. |
| `BROOKSTREAM_DATA` | `./data` (`/data` in Docker) | Where everything is kept |
| `BROOKSTREAM_PORT` | `8790` | |
| `BROOKSTREAM_REFRESH_MINUTES` | `30` | How often the feeds are read |

Shows can also be listed by hand in `data/shows.json`, for example to follow a show that no phone has subscribed to:

```json
{"shows": [{"feed": "https://example.com/feed.xml", "category": "Science"}]}
```

## What's in the data folder

```
shows.json                 optional: shows you list by hand
records/<key>.json         progress, skips, subscriptions… (what the app writes)
public/podcasts/           podcasts.json, shows/<id>.json, art/<id>.jpg, adfree/index.json (served at /files/podcasts/)
```

Back up the folder to back up everything.

## API

| Request | |
|---|---|
| `GET /api/ping` | `{"name": "brookstream", "version", "features"}`, no token needed |
| `GET /api/records/<key>` | `{"data": {...}, "summary", "at"}`, or 404 when there's none yet |
| `PUT /api/records/<key>` | Body `{"data": {...}, "summary": "..."}` |
| `POST /api/refresh` | Read the feeds now |
| `GET /files/<path>` | Published files, with byte ranges |

The records the app uses are described in [android/README.md](../android/README.md#server-apis-for-implementers).

## Security

- Use a token, and keep the server on your home network or behind a VPN (WireGuard, Tailscale). It speaks plain HTTP; put a reverse proxy with TLS in front if it must be reachable from outside.
- `/files/` is readable without the token, so the phone's player and image loader can use the links directly. It holds only show lists, cover art and audio, never your progress.

## Development

```sh
cd server
python3 -B -m unittest discover -s tests -t .
```

Tests use a fictional feed (`tests/fixtures/feed.xml`) and never touch the network.
