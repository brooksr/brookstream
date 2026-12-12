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

## Contributing a case

Write a short original transcript with an opaque ID, increasing timestamps and a duration. Add reference ranges and explain the boundary when it is ambiguous. Include a negative example when possible. Use fictional names, avoid personal details and never submit copied transcripts or recordings without permission. Run the tests after adding the example, and add an entry for the new ID to example.json (an empty array is fine) so the example still has one answer per clip. The scorer tests cover the original four clips. See [CONTRIBUTING.md](../CONTRIBUTING.md) for the case format and review rules.

Potential next cases include two adjacent sponsors, an interrupted read, a host discussing an advertiser critically and a transcript with a misspelled brand.

Run the bundled browser heuristic independently of the model using Node.js and Python.

    python3 score.py --inputs | node detect.cjs > predictions.json
    python3 score.py predictions.json
