# Roadmap

These are ideas and a record of past work. There are no promised features or delivery dates.

Brookstream is becoming a self-hosted personal media hub: podcasts without ads, public-domain audiobooks, internet radio, RSS news without an algorithm, and a watch list, on a server you own with an Android app and a browser player.

## 1. Android app in the open (now)

- [x] The full app as `android/core` plus a public `android/app`, with every household-specific integration behind `Addons`
- [x] Starter lists only: general news feeds, LibriVox picks, an empty show list
- [x] In-app setup for a server address and token (Settings → Server; the token is kept encrypted)
- [x] OPML import and export (Settings → Your shows)
- [x] CI builds the APK
- [x] Screenshots (README), with public shows and books only

## 2. The server (`server/`, Docker Compose)

One container that does the heavy work ahead of time, so the phone doesn't:

- [x] v0.1: feed refresh and the published show list (`podcasts/…`), shared records (`progress`, `skips`, `subscriptions`…), the phone's subscriptions as the server's show list, token auth, byte-range files, Docker Compose
- [x] Ad-free copies:
  - each download transcribed by any OpenAI-compatible speech-to-text server or the built-in faster-whisper (publisher transcripts leave out inserted ads, so they're used only when they line up)
  - ads found by any OpenAI-compatible model (or the conservative rules)
  - cut with ffmpeg, with safety limits: unsure ads only offered, never more than a third of an episode cut
- [x] Chapters, summaries and searchable transcripts from the same pass
- [x] Your own audiobooks, music, movies and shows from local folders (the media server API), matched to the Watch list by IMDb id or TMDB lookup
- [x] The Watch list from TMDB with your own API key, for the services and region you choose (attribution shown)
- [x] Backups of the server's state: nightly, download, restore
- [x] Ad detection measured per model on the [`sponsor_eval`](sponsor_eval/README.md) benchmark, with a recommended default (Qwen4-35B-A3B, see [Models we've tested](README.md#models-weve-tested))
- [x] Long episodes read in overlapping windows, and speech-to-text in pieces, so three-hour shows fit in memory
- [x] Add-ons for the server, as the app has: your own speech-to-text, model, records and feed extras (`BROOKSTREAM_ADDONS`)
- [x] Feeds matched to the show's YouTube channel (a Watch button, and video-only episodes)
- [x] IMDb ratings and awards (Oscars, Golden Globes, BAFTAs, Emmys, festival prizes) on the Watch list
- [ ] Breaks found from their first second: the reader sometimes starts an inserted break 10–40 s late
- Measured and set aside (December 2026): recognizing inserted ads by comparing several downloads and fingerprints of
  ads already found. On 40 real episodes (39 hours), transcript reading alone caught the same breaks but for their edges,
  and also cut 31 minutes of host-read ads that every download has; the fingerprints also cut news clips that several
  shows played, as if they were shared ads.

Processed episodes stay on your server: Brookstream never redistributes modified audio.

## 3. The browser player

- [x] Served by the server at its own address: its shows, ad-free copies with their transcripts, your books and music, and progress kept in step with the phone
- [x] Watch and your video library in the browser (search, your services, what's in your library, play in the page)
- [x] Subscribing from the browser: the server follows the feed (so publishers that block browsers work too), and the phone gets it
- [x] Laid out like the app: the same five tabs (Shows, Books, Music, News, Watch), screens, mini player and full player; Apple's directory, LibriVox, SomaFM and Radio Browser work with no server, and the server reads the feeds that block browsers (`/api/fetch`)

## Later

- Multi-user households (profiles, per-person progress)
- Semantic search across transcripts and news
- F-Droid listing
