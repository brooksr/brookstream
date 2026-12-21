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

## Ideas for listening and watching

These are possibilities, in no fixed order. Some depend on a server, an external service or a future client. Each section starts with what works today where there's overlap.

### Pick up where you left off

Android has an Up next queue. Playing an album replaces the active queue. The browser queue lasts for the current tab. Brookstream's server already shares subscriptions and progress.

- Keep independent queues for podcasts, music and audiobooks. Switch from a half-finished episode to an album and back without losing the episode, its speed or what was queued next.
- Add a home dashboard with Continue Listening, a new-episode inbox, favorite shows and recently played albums.
- Save and name queues, insert a track next or last, and share playlists using public links or portable files. Keep private feed URLs and server credentials out of exports.
- Sync queues, history, playlists and the active item across devices through your own server. Handle changes made offline and let the listener choose which position to resume when devices disagree.
- Give household members separate profiles, subscriptions, progress and listening history. Allow a PIN or password on the screen for adding feeds.

### Finding and following podcasts

Direct RSS and Atom subscriptions, Apple directory search and Android OPML import and export already work.

- Support private feeds with passwords or access tokens. Store credentials separately, redact them in logs and backups, and keep them out of requests to unrelated hosts.
- Offer additional directory searches through Podcast Index and gPodder.net where available.
- Add an OPML import preview with duplicate detection and a way to restore subscriptions with their folder layout.
- Explore optional subscription and playback sync with gPodder.net, compatible self-hosted services and Podverse accounts.

### Spoken audio, chapters and highlights

Android already has variable speed, a sleep timer, Podcasting 2.0 JSON chapters, MP3 ID3 chapters for selected shows and timed VTT, SRT and JSON transcripts.

- Remember speed by show or book, preserve pitch and offer silence skipping for speech. Keep music at normal speed and preserve intentional pauses by default.
- Extend the sleep timer to the end of a chapter or track, with an optional fade-out.
- Detect embedded MP3 chapters automatically and read Podlove Simple Chapters and VorbisComment chapters. Show where chapters came from when the publisher and server both provide them.
- Save publisher transcripts and subtitle files for offline reading. Export SRT or VTT and keep timestamps aligned with the original or ad-free version being played.
- Bookmark passages with notes, copy a timestamped link and export a short audio or video clip when the listener has permission. Map shared timestamps back to the original recording.
- Search transcripts and news by meaning, then jump directly to the matching passage.
- Play video podcast enclosures and live audio or video feeds in the player. Indicate when a live event starts and when a replay becomes available.

### Downloads, storage and portable players

Android can already save server copies on unmetered connections and rotate out completed and older episodes.

- Schedule refreshes and automatic downloads per feed, including feeds used without a server. Allow Wi-Fi, selected networks, charging and time-window rules.
- Set per-show episode limits and a total storage budget. Choose when to remove played episodes or expire unplayed ones. Pin keepers and preview what cleanup would remove.
- Download albums, playlists and books for offline use. Resume interrupted transfers and show space used by each library.
- Choose an SD card or custom folder. Offer filename templates, cover art and ID3 or Ogg metadata for exported copies.
- Offer optional server or desktop conversion presets for volume normalization, MP3, Ogg and Rockbox-compatible MP4. Preserve originals.
- Sync selected episodes, playlists and artwork to USB music players and Rockbox devices. Preview additions and removals before copying.

### Music library and discovery

The server indexes local albums and tracks. Android and the browser can play albums and shuffle music.

- Browse artists, discographies, genres and folders, including on-device Android folders. Include or exclude selected paths from the library.
- Add favorite tracks, albums and artists, custom playlists and a listening history that can be paused or cleared.
- Build smart playlists for Recently Played, Most Played, Never Played, Rediscover and Forgotten Favorites. Let listeners see and change the selection rules.
- Explore local artist radio and daily mixes based on genre, tempo, mood or similar tracks. Support natural-language searches such as “quiet instrumental albums I haven't played lately.”
- Find duplicates, low-quality copies and missing artwork or tags. Preview metadata edits for title, artist, album, disc and track before writing changes.
- Prefer local artwork and offer optional artist image and album cover downloads.
- Show private listening statistics by day, month and year, including top artists, shows and books, time saved by skips and speed changes, and an annual recap. Exclude private sessions.

### Sound and lyrics

- Test gapless transitions with live albums and continuous mixes, both offline and streamed. Preload the next track where needed.
- Read ReplayGain track and album tags. Preserve relative levels within an album, use track gain for shuffle and offer local loudness analysis when tags are missing.
- Explore a configurable equalizer with up to 15 bands, saved profiles per output device and AutoEq headphone correction imports.
- Read embedded lyrics and adjacent LRC or TTML files. Highlight the current line or word, tap to seek and show translations alongside the original.
- Provide timing adjustments and a lyrics editor. Explore optional automatic downloads from permitted sources and local transcription and alignment for music you own.

### Controls, accessibility and handoff

Android already has Android Auto integration, a media session for system controls, light and dark themes and optional Material You colors.

- Browse personal albums and playlists in Android Auto. Test Bluetooth, headset, steering wheel and lock screen controls across music and spoken audio.
- Add resizable home screen widgets for playback, Up next and resuming a favorite show. Improve lock screen artwork and actions.
- Test TalkBack reading order, large text, contrast, keyboard navigation and screen-reader access to player controls, chapters and timed text. Check VoiceOver in the browser and explore CarPlay if an iOS client exists.
- Hand off playback to desktop players or Sonos with the current position. Avoid exposing permanent server credentials to receiving devices.

### Optional connections and privacy

- Offer HTTP and SOCKS proxy settings, including routing through Tor. Explain which requests use the proxy and what happens when it is unavailable.
- Allow opt-in Last.fm and ListenBrainz scrobbling with per-library controls, offline retry and a private listening mode.
- Explore Podcasting 2.0 creator support through external wallets, including Value-for-Value streaming payments and boostagrams. Show limits and require explicit consent before spending.
- Explore decentralized episode comments and followable listener profiles with blocking, reporting and controls over what leaves the device.
- Keep third-party integrations optional. Core playback should work without a Brookstream account or analytics.

## Ideas for news and reading

Android already reads RSS and Atom, discovers feeds on websites and follows Google News searches. It caches recent headlines and summaries, remembers read items and removes duplicates by link or title. Both players offer categories and a chronological timeline. The optional self-hosted server can fetch feeds that browsers cannot read directly.

### Bring sources together

- Add JSON Feed and news-specific OPML import and export. Preserve nested folders, preview duplicates and keep private subscription links out of shareable exports.
- For sites without a feed, let the user select headlines and links on a public page and preview a generated feed. Respect publisher access rules and report when a layout change breaks extraction.
- Collect email newsletters through a mailbox or forwarding aliases the reader controls. Keep newsletter content private and block remote tracking images by default.
- Offer a combined timeline for articles, YouTube channels, podcasts, Google News alerts, Mastodon and Bluesky. Let readers choose sources and media types or keep each timeline separate.
- Give each feed its own refresh interval on the server. Show the last successful refresh, explain errors and back off when a publisher asks clients to slow down.

### Read now, save for later or listen

- Extract full text and images when a feed contains only a summary and the publisher permits access. Keep the author, date, source link and an easy way to open the original.
- Save standalone web pages, PDFs and EPUBs alongside feed items. Cache selected articles and images for offline reading with storage limits and a way to pin keepers.
- Adjust fonts, text size, line spacing and margins. Offer light, dark and OLED black themes, with compact headlines, magazine cards, newspaper columns or continuous scrolling.
- Narrate articles with on-device or self-hosted text-to-speech. Queue a story alongside podcasts, skip by paragraph and resume reading at the last spoken sentence.
- Assemble a morning briefing from chosen feeds with a time budget. Let readers switch between headlines, summaries and full articles, with a link to every original.

### Find, filter and organize

- Add nested folders, tags, stars and read/unread filters. Support configurable swipes and marking everything above or below an item as read, with undo.
- Search the full text of feeds, saved documents and archived articles by source, author, tag and date. Turn a saved query into a live feed of new matches.
- Match keywords, authors, sources or tags to mute, highlight, tag, star or mark stories read. Preview matches before enabling a rule and require explicit opt-in for forwarding to a named destination.
- Offer optional filters that learn from reader feedback. Show why an item was hidden and let readers review muted items or reset preferences.
- Group syndicated copies despite tracking parameters or minor headline changes. Keep every source accessible and distinguish independent coverage from identical copies.
- Offer on-demand summaries and inline translation with a local model. Keep the original beside the result and link summary points to supporting passages.

### Sync, annotate and share

- Sync subscriptions, folders, read status, stars, saved stories, notes and reading position between Android and the browser through Brookstream. Reconcile changes after offline reading.
- Explore optional Feedbin, FreshRSS and Miniflux connections, plus platform sync such as iCloud for a future Apple client.
- Highlight passages and add margin notes. Export selected text, notes and source links as Markdown for Obsidian or send them to Notion, Slack or Zapier through optional integrations.
- Explore shared folders and dashboards for households or teams. Allow publishing a curated feed of public links and commentary with a preview that excludes personal notes, newsletters and private URLs.

## Ideas for Watch

Watch already shows availability by service and region, IMDb ratings and awards. The server matches local movies and shows to titles and reads local artwork. Android plays files directly, remembers a resume point on the device and uses FFmpeg for some audio and subtitle formats.

### First picks for everyday viewing

- **Continue Watching and Next Up.** Sync progress and watched status between Android and the browser per profile. Offer the next unwatched episode, keep autoplay optional and let viewers undo a mistaken completion.
- **One result per title.** Search personal libraries and selected streaming services together. Group resolutions and editions under one title, show where each version plays and keep separate resume points for different cuts.
- **Playback information.** Show the active video, audio and subtitle tracks, resolution, HDR mode and bitrate. When playback fails, identify the incompatible track and suggest another version or a supported conversion.
- **Accessible track selection.** Switch languages, dubs, audio descriptions and captions during playback. Remember preferences by profile and allow exceptions for a series.
- **Travel downloads.** Save a movie, episode or season from your server with a choice of quality and languages. Estimate storage first, resume interrupted downloads and reconcile progress after reconnecting.
- **Skip recap, intro or credits.** Offer one-tap skips with undo. Keep automatic skipping opt-in, preserve cold opens and post-credit scenes, and test on episodes with different edits before trusting a match.

### Video, audio and controls

- Prefer direct play. If only the container is incompatible, repackage the streams without re-encoding. If a track or connection requires it, explore hardware-accelerated server transcoding with adaptive bitrate and resolution.
- Publish tested combinations of client, container and codec. Cover MKV, MP4, AVI, HEVC/H.265 and AV1, and investigate playback of unencrypted ISO images with title selection.
- Test 4K and 8K playback, HDR10, HDR10+ and Dolby Vision profiles on compatible displays. Offer HDR-to-SDR tone mapping when needed.
- Distinguish audio decoded on the device from passthrough to a receiver. Check Dolby Atmos, Dolby TrueHD, DTS-HD Master Audio and 24-bit lossless output across supported devices.
- Add speed control, chapter markers, thumbnail seeking, frame stepping, A–B repeat, optional video filters and an audio equalizer.
- Add Android picture-in-picture and explore Google Cast, AirPlay and DLNA handoff. Preserve the position when switching screens and keep permanent server credentials off receivers.

### Subtitles and accessibility

- Find embedded tracks and nearby subtitle files by language. Test SRT, ASS/SSA, WebVTT and PGS. Offer font, size, color and background controls for text captions and scaling for image subtitles.
- Adjust audio and subtitle offsets independently in milliseconds. Preview, reset and save corrections for the exact edition.
- Offer opt-in subtitle search through providers such as OpenSubtitles. Show what title or file information leaves the device and preview timing before saving a match.

### Library and discovery

- Extend TMDB metadata with cast, trailers and episode details. Explore TVDB as an optional source. Prefer local .nfo files and artwork overrides, and preserve manual match corrections during rescans.
- Group franchises in release or story order. Build custom watchlists, playlists and saved filters such as “unwatched films under 90 minutes available tonight.”
- Flag newly available titles and returning series on selected services. Link to authorized commercial catalogs and explore free ad-supported streaming TV (FAST) channels where providers permit playback.
- Explore optional two-way Trakt sync for watched status, progress and ratings. Preview conflicts before importing history and exclude private sessions.

### Live TV and remote access

- Connect over-the-air tuners and user-provided IPTV playlists to an electronic program guide (EPG). Schedule one-time or series DVR recordings, flag tuner conflicts and offer reversible commercial skips on recordings.
- Browse NAS shares directly via SMB, NFS, WebDAV or FTP. Explore optional Google Drive, Dropbox and OneDrive playback without requiring a Brookstream server.
- Document encrypted remote access through a VPN such as Tailscale or a self-managed HTTPS reverse proxy. Evaluate user-operated relays and bandwidth limits for slower connections.

### Household and shared viewing

- Give each profile its own home screen, viewing history and recommendations. Add PIN locks and age-rating restrictions, including a policy for unrated titles.
- Allow revocable access to specific libraries with per-viewer bitrate limits, simultaneous stream limits and bandwidth quotas.
- Explore watch parties with synchronized play, pause and seek, optional chat or voice reactions and recovery after buffering. Each viewer supplies their own authorized access to the title.

## Administration and distribution

- Add a desktop command-line interface for listing and importing feeds, refreshing subscriptions, managing downloads and inspecting storage.
- Explore an F-Droid listing, a self-hosted F-Droid repository and IzzyOnDroid eligibility separately. None is required to install a signed GitHub release through Obtainium.
