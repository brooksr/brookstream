# Roadmap

Brookstream is becoming a self-hosted personal media hub: podcasts without ads, public-domain audiobooks, internet radio, RSS news without an algorithm, and a watch list, on a server you own with an Android app and a browser player.

## 1. Android app in the open (now)

- [x] The full app as `android/core` plus a public `android/app`, with every household-specific integration behind `Addons`
- [x] Starter lists only: general news feeds, LibriVox picks, an empty show list
- [x] In-app setup for a server address and token (Settings → Server; the token is kept encrypted)
- [x] OPML import and export (Settings → Your shows)
- [x] CI builds the APK
- [ ] Screenshots with a synthetic library

## 2. The server (`server/`, Docker Compose)

One container that does the heavy work ahead of time, so the phone doesn't:

- [x] v0.1: feed refresh and the published show list (`podcasts/…`), shared records (`progress`, `skips`, `subscriptions`…), the phone's subscriptions as the server's show list, token auth, byte-range files, Docker Compose
- [x] Ad-free copies:
  - transcripts from the publisher or any OpenAI-compatible speech-to-text server
  - ads found by any OpenAI-compatible model (or the conservative rules)
  - cut with ffmpeg, with safety limits: unsure ads only offered, never more than a third of an episode cut
- [x] Chapters, summaries and searchable transcripts from the same pass
- [x] Your own audiobooks, music, movies and shows from local folders (the media server API), matched to the Watch list by IMDb id or TMDB lookup
- [x] The Watch list from TMDB with your own API key, for the services and region you choose (attribution shown)
- [x] Backups of the server's state: nightly, download, restore
- [x] Ad detection measured per model on the [`sponsor_eval`](sponsor_eval/README.md) benchmark, with a recommended default (Qwen4-35B-A3B, see [Models we've tested](README.md#models-weve-tested))
- [x] Long episodes read in overlapping windows, and speech-to-text in pieces, so three-hour shows fit in memory
- [ ] Ads that repeat across episodes (dynamic insertion) recognized from earlier copies
- [ ] Learning from your skips (the `skips` record) and audio fingerprints of ads already found

Processed episodes stay on your server: Brookstream never redistributes modified audio.

## 3. The browser player

- [x] Served by the server at its own address: its shows, ad-free copies with their transcripts, your books and music, and progress kept in step with the phone
- [ ] Watch and your video library in the browser
- [ ] Subscribing from the browser (today the phone's list is the server's)

## Later

- Multi-user households (profiles, per-person progress)
- Semantic search across transcripts and news
- F-Droid listing
