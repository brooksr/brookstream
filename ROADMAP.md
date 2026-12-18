# Roadmap

Brookstream is becoming a self-hosted personal media hub: podcasts without ads, public-domain audiobooks, internet radio, RSS news without an algorithm, and a watch list, on a server you own with an Android app and a browser player.

## 1. Android app in the open (now)

- [x] The full app as `android/core` plus a public `android/app`, with every household-specific integration behind `Addons`
- [x] Starter lists only: general news feeds, LibriVox picks, an empty show list
- [ ] In-app setup for a server address and token (no build-time configuration)
- [ ] Screenshots with a synthetic library; CI builds the APK
- [ ] OPML import and export

## 2. The server (`server/`, Docker Compose)

One container that does the heavy work ahead of time, so the phone doesn't:

- [ ] Feed refresh and the published show list (`podcasts/…`), plus the `progress`, `skips`, `adfree-requests` and `cast` records (the HomeServer API in [android/README.md](android/README.md))
- [ ] Ad-free copies: transcription (faster-whisper or MLX Whisper), ad detection by a local model through any OpenAI-compatible endpoint (llama.cpp's `llama-server`, MLX) with an optional hosted fallback, and cutting. Gated by the [`sponsor_eval`](sponsor_eval/README.md) rule: no program audio lost.
- [ ] Chapters, summaries and searchable transcripts from the same pass
- [ ] Your own audiobooks, music and video from local folders (the media server API)
- [ ] The Watch catalogue from TMDB with your own API key (attribution shown)
- [ ] Backups of the server's state

Processed episodes stay on your server: Brookstream never redistributes modified audio.

## 3. The browser player (`web/`)

- [ ] Today's single-page player, served by the server and using the same APIs, so a laptop or TV browser gets the full library

## Later

- Multi-user households (profiles, per-person progress)
- Semantic search across transcripts and news
- F-Droid listing
