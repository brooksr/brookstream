import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from brookstream_server.studio import BEDS, Studio, reading, turns, unnoted
from brookstream_server.studio_audio import LEVELS, RATE, Piece, breaks, clean, gaps, pieces, render, spoken, takes
from brookstream_server.studio_sound import SCAPES, Scape, jingle, loudness

RNG = np.random.default_rng(1)


def talk(text, pause=.4, hiss=.0, level=.1):
    """A stand-in voice: a buzz as long as each sentence's letters, with a pause between sentences."""
    out = []
    for sentence in re.split(r'(?<=[.!?])\s+', text):
        t = np.arange(int(len(sentence) * .06 * RATE)) / RATE
        out += [sum(np.sin(2*np.pi*f*t) for f in (180, 720, 1500)) * level * (.8 + .2*np.sin(2*np.pi*4*t)), np.zeros(int(pause*RATE))]
    audio = np.concatenate(out[:-1])
    return audio + RNG.normal(size=len(audio)) * hiss


class Voice:
    voices = {'One': 'one', 'Two': 'two', 'Actor': 'actor'}
    directed = ('Actor',)

    def __init__(self, pause=.4):
        self.said = []
        self.pause = pause

    def speak(self, voice, line, speed):
        self.said.append((voice, line, speed))
        return talk(line, self.pause, .004 if voice == 'two' else 0, .03 if voice == 'two' else .12)


def show(**more):
    return {**dict(id='a', profile='Custom', voice='One', second='Two', bed='Off', jingle='Off', minutes=1), **more}


def decode(path):
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(path), '-f', 'f32le', '-ar', str(RATE), '-ac', '2', '-'])
    return np.frombuffer(raw, '<f4').reshape(-1, 2).T


class NotesTest(unittest.TestCase):
    def test_notes_are_never_spoken(self):
        script = '[warmly]\nA: Hello there. [pause 4s] [softly] Sit with me.\n[a private aside] B: Of course.\n[long pause]'
        lines = turns(script, 2)
        self.assertEqual([v for v, _ in lines], [0, 1])
        said = ' '.join(p.text for _, line in lines for p in reading(line))
        self.assertEqual(re.sub(r'\s+', ' ', said).strip(), 'Hello there. Sit with me. Of course.')
        self.assertEqual(unnoted('Hello [softly] you'), 'Hello you')

    def test_pauses_and_styles(self):
        got = reading('One. [pause 4 seconds] Two. [slowly, softly] Three. [normal] Four. [rest for 1 minute]')
        self.assertEqual([p.rest for p in got if p.rest], [4, 60])
        three, four = [p for p in got if p.text in ('Three.', 'Four.')]
        self.assertLess(three.speed, 1)
        self.assertLess(three.gain, 0)
        self.assertEqual((four.speed, four.gain, four.note), (1, 0, ''))
        self.assertEqual(reading('[pause 999s]')[0].rest, 120)

    def test_only_notes_is_an_empty_script(self):
        with self.assertRaises(ValueError):
            turns('[softly]\n[pause 3s]', 1)


class TakesTest(unittest.TestCase):
    def test_lines_are_recorded_together_and_notes_or_speakers_part_them(self):
        parts = pieces([(0, 'The lamp is on tonight. The house is quiet now.'), (0, 'You can set it down.'), (1, 'So can I, my friend.')], 'Sleep', 320)
        self.assertEqual([len(t) for t in takes(parts, 320)], [3, 1])
        parts = pieces([(0, 'The lamp is on tonight. [pause 9s] The house is quiet now.')], 'Meditation', 320)
        self.assertEqual([len(t) for t in takes(parts, 320)], [1, 1])
        self.assertEqual(parts[0].pause, 9)

    def test_no_words_lost_from_a_long_sentence(self):
        text = ' '.join('word%d' % i for i in range(200)) + '.'
        parts = pieces([(0, text)], 'News', 320)
        self.assertEqual(' '.join(p.text for p in parts), text)
        self.assertTrue(all(len(p.text) <= 320 for p in parts))

    def test_pauses_are_matched_to_sentences(self):
        texts = ['The lamp is on tonight and the street is still.', 'Rest here.', 'There is nothing left to finish.']
        audio = talk(' '.join(texts))
        found = breaks(audio, texts)
        self.assertEqual(found, gaps(audio))
        self.assertEqual(breaks(talk(' '.join(texts), 0), texts), [None, None])


class SpokenTest(unittest.TestCase):
    def test_abbreviations_do_not_stop_the_voice(self):
        for written, said in {
                'The U.S. Senate and the U.K. agreed.': 'The US Senate and the UK agreed.',
                'It left the U.S. The vote is at 7 a.m. today.': 'It left the US. The vote is at 7 AM today.',
                'She lives in Washington, D.C.': 'She lives in Washington, DC.',
                'Starting at 6:30p.m. Tuesday': 'Starting at 6:30PM Tuesday',
                'Mr. Hale met Dr. Moss of St. Albans.': 'Mister Hale met Doctor Moss of Saint Albans.',
                'A poem by T. S. Eliot. Rest now.': 'A poem by T S Eliot. Rest now.',
                'Harold W. Finch has a Ph.D. in tea.': 'Harold W Finch has a PhD in tea.',
                'They chose plan B. The rest went home.': 'They chose plan B. The rest went home.',
                'Walk down Main St. The shop is open.': 'Walk down Main St. The shop is open.'}.items():
            with self.subTest(written):
                self.assertEqual(spoken(written), said)
        parts = pieces([(0, 'The U.S. Senate voted on the bill today.')], 'News', 320)
        self.assertEqual([p.text for p in parts], ['The US Senate voted on the bill today.'])


class RenderTest(unittest.TestCase):
    def render(self, voice, setup, lines):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'a.mp3'
            length, chapters = render(voice, setup, lines, path)
            return length, chapters, decode(path)

    def test_calm_lines_are_one_take_with_long_rests(self):
        voice = Voice()
        lines = [(0, 'The lamp is on tonight.'), (0, 'You can set it all down.')]
        _, _, audio = self.render(voice, show(profile='Sleep'), lines)
        self.assertEqual([s[1] for s in voice.said], ['The lamp is on tonight. You can set it all down.'])
        level = np.sqrt(np.mean(audio[0][:audio.shape[1]//240*240].reshape(-1, 240)**2, axis=1))
        loud = np.flatnonzero(level > level.max()*.1)
        self.assertGreater(np.diff(loud).max(), 230)   # over 2.3 s of rest

    def test_a_voice_that_runs_lines_together_is_recorded_apart(self):
        voice = Voice(pause=0)
        self.render(voice, show(profile='Sleep'), [(0, 'The lamp is on tonight.'), (0, 'You can set it all down.')])
        self.assertEqual([s[1] for s in voice.said][1:], ['The lamp is on tonight.', 'You can set it all down.'])

    def test_never_digital_silence_and_voices_match(self):
        voice = Voice()
        _, _, audio = self.render(voice, show(), [(0, 'This is the first voice speaking.'), (1, 'This is the second voice, recorded with hiss.')])
        middle = audio[0][RATE:-RATE]
        level = np.sqrt(np.mean(middle[:len(middle)//2400*2400].reshape(-1, 2400)**2, axis=1))
        self.assertGreater(level.min(), 1e-5)
        one, two = clean(talk('A line of speech here.', level=.12)), clean(talk('A line of speech here.', hiss=.004, level=.03))
        self.assertLess(abs(20*np.log10(loudness(one)/loudness(two))), 1)

    def test_only_a_voice_that_acts_is_given_the_note(self):
        voice = Voice()
        line = 'It was very late. [like a secret] Come and see this. [normal] Then we went home.'
        self.render(voice, show(), [(0, line)])
        self.assertEqual(' '.join(s[1] for s in voice.said), unnoted(line))
        self.assertEqual(len(voice.said), 3)
        voice.said.clear()
        self.render(voice, show(voice='Actor'), [(0, line)])
        self.assertEqual([s[1] for s in voice.said], ['It was very late. [like a secret] Come and see this. Then we went home.'])

    def test_jingles_frame_the_episode_and_move_the_chapters(self):
        lines = [(-1, 'Opening'), (0, 'Hello and welcome back.'), (-1, 'Weather'), (0, 'Rain is on the way today.')]
        plain, chapters, _ = self.render(Voice(), show(), lines)
        framed, moved, audio = self.render(Voice(), show(jingle='5 seconds', bed='Rain'), lines)
        self.assertAlmostEqual(framed-plain, 9.4, delta=1.1)
        self.assertEqual((chapters[0]['start'], moved[0]['start']), (0, 0))
        self.assertAlmostEqual(moved[1]['start']-chapters[1]['start'], 4.35, delta=1)
        self.assertAlmostEqual(audio.shape[1]/RATE, framed, delta=1)


class SoundTest(unittest.TestCase):
    def test_every_soundscape_loops_without_a_seam(self):
        self.assertEqual(set(SCAPES), set(BEDS)-{'Off'})
        for name in SCAPES:
            for layer in Scape(name).layers:
                with self.subTest(name):
                    self.assertTrue(np.isfinite(layer).all())
                    seam = np.abs(layer[:, 0]-layer[:, -1]).max()
                    self.assertLessEqual(seam, np.abs(np.diff(layer)).max()*1.01)
                    self.assertLess(np.abs(layer).max()*.085*10**(LEVELS['High']/20), .5)

    def test_jingles_are_stable_and_differ_by_tune(self):
        for profile in ('Sleep', 'News', 'Book Club', 'Custom'):
            for seconds in (3, 5, 8, 10):
                a = jingle(show(profile=profile), seconds)
                self.assertEqual(a.shape, (2, seconds*RATE))
                self.assertLess(np.abs(a[:, -240:]).max(), np.abs(a).max()*.05)
        self.assertTrue(np.array_equal(jingle(show(tune=5), 3), jingle(show(tune=5), 3)))
        self.assertFalse(np.array_equal(jingle(show(tune=5), 3), jingle(show(tune=6), 3)))

    def test_sample_is_kept_and_episode_music_overrides_the_show(self):
        class Provider(Voice):
            models = ['local']
            def sample(self, setup, path):
                self.setup = setup
                path.write_bytes(b'audio')
            def render(self, setup, lines, path):
                self.setup = setup
                path.write_bytes(b'audio')
                return 1
        with tempfile.TemporaryDirectory() as d:
            provider = Provider()
            studio = Studio(d, provider)
            name = studio.sample(dict(profile='Sleep', bed='Rain', tune=9))['audio']
            self.assertRegex(name, r'^[a-f0-9]{32}\.mp3$')
            self.assertTrue((studio.root/name).is_file())
            self.assertEqual(name, studio.sample(dict(profile='Sleep', bed='Rain', tune=9))['audio'])
            self.assertEqual((provider.setup['level'], provider.setup['jingle']), ('Medium', '5 seconds'))
            sid = studio.update(dict(action='show', title='Tea', bed='Dusk', voice='One', second='Two'))['id']
            studio.update(dict(action='episode', showId=sid, script='Hello.', mode='Verbatim', bed='Ocean'))
            studio.worker.shutdown()
            self.assertEqual(provider.setup['bed'], 'Ocean')
            self.assertEqual(json.loads(studio.path.read_text())[0]['bed'], 'Dusk')
            with self.assertRaises(ValueError):
                studio.sample(dict(profile='Sleep', bed='Trumpets'))


if __name__ == '__main__':
    unittest.main()
