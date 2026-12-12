# Brookstream

A local podcast and media player that runs as a single web page. It can **suggest or skip sponsor breaks** when you give it a skip file or a timed transcript. Nothing is skipped automatically unless you turn that on for the recording you're playing.

- No account, server, build step or dependencies: open `index.html` and play.
- Subscriptions, episode lists and playback positions stay in your browser.
- Skips are conservative by design. Losing part of the show is treated as worse than hearing an ad.
- Includes a small offline benchmark ([`sponsor_eval/`](sponsor_eval/README.md)) for scoring any ad detector, whether rules, a local model or a hosted one, by how much real program audio it would cut.

> **Status:** early and experimental. The interface is deliberately plain. The benchmark has only eight fictional clips: it's useful for regressions, not for claiming accuracy.

## Quick start

```sh
git clone <repo-url> brookstream
cd brookstream
python3 -m http.server 8765 --bind 127.0.0.1    # or: npm run serve
```

Open <http://127.0.0.1:8765>. You can also open `index.html` directly from disk. A fixed local origin like the one above keeps your library in one place, because browsers store data per origin.

## What it does

| Feature | How |
|---|---|
| Play a local file | **Local media** → choose an audio or video file. It never leaves your machine. |
| Play a direct link | Paste an `http(s)` media URL → **Load link**. |
| Subscribe to a podcast | Paste an RSS or Atom feed URL → **Subscribe**. **Refresh** re-reads it on demand. |
| Import a feed file | If a publisher blocks browser requests (CORS), download the XML and use **Import feed**. Enclosure links in the file must be absolute. Re-import the same filename to update the show. |
| Resume | Positions are saved on pause, every ~10 s of playback and when the page closes. Resume is keyed by media URL. |
| Skip breaks | Load a skip file or timed transcript for the recording that's playing ([format below](#skip-files)). |

Limits: feeds up to 5 MB, the first 100 episodes listed in each feed, and `http`/`https` links only (links that embed a username or password are rejected). Seeking and resume depend on the media server supporting range requests.

## Skip files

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

## Privacy

- There is no backend, no analytics and no third-party script. The page talks only to the feed and media hosts you choose.
- Feed requests are sent without cookies and without a referrer.
- Your library (show titles, feed and episode URLs, positions) is stored in this browser's `localStorage` under `brookstream.library.v1`. Private or tokenized feed URLs are stored there too, so avoid adding them on shared devices. **Remove** clears a show and its positions.
- Local files are played through a temporary object URL and never uploaded.

## Project layout

```
index.html          Page, styles and player wiring
library.js          Feed parsing, subscriptions and resume (localStorage)
ranges.js           Skip-file validation and the skip decision (pure, tested)
detector.js         Conservative transcript-based sponsor suggestions (pure, tested)
*.test.js           Node test runner tests
sponsor_eval/       Offline benchmark: fictional cases, scorer, adapter for detector.js
```

`ranges.js` and `detector.js` have no browser dependencies, so you can reuse them in other players or in Node.

## Testing

Requires Node.js 18+ and Python 3.9+, with no packages to install.

```sh
npm test         # unit tests for ranges, detector and the scorer
npm run bench    # score detector.js against the sponsor_eval cases
```

CI runs both on every push and pull request. It fails if the built-in detector would skip any program audio.

## Bring your own detector

The benchmark doesn't care how you detect ads. Export the unlabeled inputs, run your detector, and score its predictions:

```sh
python3 sponsor_eval/score.py --inputs > inputs.json
# your detector reads inputs.json and writes {"clip-01": [[start, end], ...], ...}
python3 sponsor_eval/score.py predictions.json
```

The headline number is `content_lost_s`, the seconds of real show you would have skipped. See [`sponsor_eval/README.md`](sponsor_eval/README.md) for the scoring rules.

## Contributing

Contributions are welcome, especially new benchmark cases and feed compatibility fixes. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first. In short: use fictional data only, keep the page dependency-free, and never make skipping more aggressive without a test case showing it's safe.

## License

[MIT](LICENSE)
