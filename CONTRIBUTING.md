# Contributing to Brookstream

Thanks for helping. Brookstream is small on purpose, and these notes keep it that way.

## Ground rules

1. **No real listening data.** Don't commit recordings, real transcripts, private or tokenized feed URLs, listening history, or screenshots that show any of them. Benchmark cases must be original fictional text. Inventing sponsor names is encouraged. `.gitignore` already blocks common media and caption files.
2. **Losing the show is worse than hearing an ad.** A change that raises recall but skips even one second of program audio on the benchmark won't be merged. New automatic behavior must stay opt-in for each recording.
3. **No build step, no dependencies.** The player is plain HTML and JavaScript that works when opened from disk. Tests use only the Node test runner and the Python standard library.
4. **Keep logic pure and testable.** Put decision logic in modules like `ranges.js` and `detector.js` that don't touch the DOM, and cover it with tests.

## Development

```sh
python3 -m http.server 8765 --bind 127.0.0.1   # then open http://127.0.0.1:8765
npm test
npm run bench
```

For UI changes, check at least: subscribe (RSS and Atom), import a feed file, refresh, remove, resume after reload, a direct link, a local file, a skip file with auto-skip on and off, and a timed transcript.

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
