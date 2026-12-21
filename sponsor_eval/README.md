# How much of the show would you lose?

A tiny offline benchmark for podcast ad detectors. Eight fictional clips cover host reads, two breaks, editorial mentions, a classroom example, parody, an expired sponsorship, an editing exercise and a denied sponsorship. The primary safety measure is how many seconds of actual program material a detector would skip.

Python 3.9+ and the standard library are enough. No accounts, audio files, model downloads or network access are required to score a run. This is a draft test set for discussion and regression tests. Eight clips cannot establish production accuracy.

## Run

From this folder:

    python3 -m unittest discover
    python3 score.py --inputs > inputs.json
    python3 score.py example.json

From the repository root, `npm test` runs these tests and `npm run bench` scores the bundled browser detector.

Give only the exported inputs to the detector. Each line is a pair containing its start time in seconds and its text. A line ends at the next timestamp or the clip duration. Keep the labels in cases.json away from the model.

Return one array per clip ID, including an empty array for a clip without ads. Each range starts at the first paid line and stops immediately before normal content resumes. Use seconds from the beginning of the clip. Overlaps count once. Missing answers, negative times and out-of-bounds ranges are rejected.

The deliberately imperfect example detects 33 seconds of advertising, misses 16 seconds and removes 15 seconds of program audio. It is a scoring demonstration, not model output. Precision is detected ad seconds divided by all seconds skipped. Recall is detected ad seconds divided by all labeled ad seconds. Undefined ratios are null.

## Long episodes and model runs

The eight clips are short enough that every model we tried, and the built-in rules, get them right. `long_cases.json` adds ten fictional episodes, from 7 minutes to 3 hours 18 minutes long. The longest goes to the model in overlapping 20-minute windows, the same way the server reads long episodes. They have pre- and post-rolls, host reads that never say "sponsor", two sponsors back to back, a promo for another show, a read that flows straight into the story, and speech-to-text output with no punctuation and misheard brand names. They also have traps: news about a company that sponsors the show, a guest announcing a book, a product review, an explanation of how podcast ads work, a former sponsor and listener mail about discount codes. One episode has no ads at all.

`tricky_cases.json` is harder still. It has complete, realistic fake ads that the show reads as material: a comedy sketch, a 1958 radio commercial, a student's ad from a copywriting class, and a rant that quotes another show's ad. It also has short brand spots with no code or web address, and ads dropped into the middle of a topic with no lead-in. `build_long.py` generates both files. The tests check that the file matches the builder and that the labels sit on line boundaries.

`bench.py` runs any OpenAI-compatible model through the server's own prompt, parser and safety rules, then scores it.

    python3 bench.py --rules
    python3 bench.py --url http://127.0.0.1:8080/v1 --model NAME --extra '{"chat_template_kwargs":{"enable_thinking":true}}'

An episode passes when, after the safety rules, fewer than 5 seconds of ads are left in and fewer than 3 seconds of the show are cut. Short clips are judged before the safety rules, because the server never cuts more than a third of an episode and these clips are mostly ad. The run also counts chapter starts within 20 seconds of a real topic change, chapters placed inside ads, replies that ran out of tokens, and time. Results go to `results/<label>.json`.

## Contributing a case

Write a short original transcript with an opaque ID, increasing timestamps and a duration. Add reference ranges and explain the boundary when it is ambiguous. Include a negative example when possible. Use fictional names, avoid personal details and never submit copied transcripts or recordings without permission. Run the tests after adding the example, and add an entry for the new ID to example.json (an empty array is fine) so the example still has one answer per clip. The scorer tests cover the original four clips. See [CONTRIBUTING.md](../CONTRIBUTING.md) for the case format and review rules.

Potential next cases include dynamically inserted ads that repeat across episodes, ads in another language, and a host who reads a sponsor's ad and then argues with it.

Run the bundled browser heuristic independently of the model using Node.js and Python.

    python3 score.py --inputs | node detect.cjs > predictions.json
    python3 score.py predictions.json

### Earlier experiment with audio fingerprints

In December 2026, a comparison across downloads and known ads covered 40 episodes
(39 hours). Transcript analysis found the same breaks apart from their edges and
caught another 31 minutes of host reads shared by all copies. Fingerprints also
matched repeated news clips. We set that approach aside to protect program audio.
