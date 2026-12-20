"""Built-in speech-to-text: faster-whisper on this machine's CPU, for a server with no speech-to-text server
to send audio to. Optional: `pip install faster-whisper "av<19"` (faster-whisper 1.2.1 passes PyAV an
argument that PyAV 19 removed). Then set BROOKSTREAM_WHISPER_URL=local and, if you like,
BROOKSTREAM_WHISPER_MODEL (default small.en: about 7x real time on a 4-core laptop; base.en is ~2.5x
faster and a little less accurate).

    python -m brookstream_server.stt AUDIO [MODEL]   -> {"model", "secs", "segments": [[start, end, text]]}

(The command line is for running it from another Python environment than the server's.)

Audio is transcribed in 10-minute chunks: faster-whisper builds the whole spectrogram up front, and a
3.5-hour episode in one go needed over 13 GB. Chunks keep it under ~1.5 GB whatever the length.
"""
import json
import os
import sys
import time

CHUNK = 600            # seconds
RATE = 16000
DEFAULT_MODEL = 'small.en'


def available():
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def segments(path, model=DEFAULT_MODEL, threads=None):
    """[(start, end, text)] for an audio file, times in seconds."""
    from faster_whisper import WhisperModel
    from faster_whisper.audio import decode_audio
    audio = decode_audio(path, sampling_rate=RATE)
    whisper = WhisperModel(model, device='cpu', compute_type='int8', cpu_threads=threads or max(1, (os.cpu_count() or 4) - 2))
    out = []
    for start in range(0, len(audio), CHUNK * RATE):
        off = start / RATE
        segs, _ = whisper.transcribe(audio[start:start + CHUNK * RATE], beam_size=1, vad_filter=True)
        out += [(round(s.start + off, 2), round(s.end + off, 2), s.text.strip()) for s in segs if s.text.strip()]
    return out


def main(argv):
    if len(argv) not in (2, 3):
        sys.exit(__doc__)
    model = argv[2] if len(argv) > 2 else DEFAULT_MODEL
    t = time.time()
    segs = segments(argv[1], model)
    json.dump({'model': 'faster-whisper ' + model, 'secs': round(time.time() - t, 1), 'segments': [list(s) for s in segs]}, sys.stdout)


if __name__ == '__main__':
    main(sys.argv)
