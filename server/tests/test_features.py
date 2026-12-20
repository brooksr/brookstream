"""Ad-free pass, media library, Watch list, backups and the browser player. No network: fakes stand in."""
import io
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

from brookstream_server import adfree, backup, catalog, media, rules, watch
from brookstream_server.app import Server

HAVE_FFMPEG = bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))


def tone(path, secs):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'sine=frequency=440:duration=%d' % secs,
                    '-c:a', 'libmp3lame', '-b:a', '32k', path], check=True)


class RulesTest(unittest.TestCase):
    def test_sponsor_read(self):
        lines = [[0, 'Welcome to the show.'], [10, 'This episode is brought to you by Parsnip Post.'],
                 [20, 'Use code RADIO at checkout.'], [40, 'Back to the antenna.'], [60, 'The end.']]
        self.assertEqual(rules.suggest(lines, 90), [[10, 40]])

    def test_editorial_is_left_alone(self):
        lines = [[0, 'Here is an old commercial, a parody:'], [10, 'Brought to you by Gizmo.'],
                 [20, 'Use code FAKE at checkout.'], [40, 'Back to the story.']]
        self.assertEqual(rules.suggest(lines, 60), [])

    def test_bad_timestamps(self):
        with self.assertRaises(ValueError):
            rules.suggest([[5, 'a'], [3, 'b']], 60)

    def test_matches_the_benchmark_baseline(self):
        """The same answers as detector.js on every benchmark clip."""
        node = shutil.which('node')
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        if not node:
            self.skipTest('node not installed')
        inputs = subprocess.run(['python3', os.path.join(root, 'sponsor_eval', 'score.py'), '--inputs'],
                                capture_output=True, text=True, check=True).stdout
        js = json.loads(subprocess.run([node, os.path.join(root, 'sponsor_eval', 'detect.cjs')], input=inputs,
                                       capture_output=True, text=True, check=True).stdout)
        for clip in json.loads(inputs):
            self.assertEqual(rules.suggest(clip['lines'], clip['duration']), js[clip['id']], clip['id'])


class PlanTest(unittest.TestCase):
    def test_sure_ads_are_cut_unsure_offered(self):
        cuts, maybe = adfree.plan([(100, 160, 'sponsor', 0.9), (300, 330, 'promo', 0.5)], 3600)
        self.assertEqual(cuts, [(100, 160, 'sponsor')])
        self.assertEqual(maybe, [(300, 330, 'promo')])

    def test_too_short_or_long_are_dropped(self):
        cuts, maybe = adfree.plan([(10, 12, 'ad', 1), (400, 1000, 'ad', 1)], 3600)
        self.assertEqual((cuts, maybe), ([], []))

    def test_close_ranges_join(self):
        cuts, _ = adfree.plan([(100, 130, 'sponsor', 0.9), (132, 160, 'sponsor', 0.8)], 3600)
        self.assertEqual(cuts, [(100, 160, 'sponsor')])

    def test_a_break_is_as_sure_as_its_ads(self):
        # A charity appeal the model was unsure of, between sure sponsors: the whole break goes.
        cuts, maybe = adfree.plan([(2946, 2978, 'ad', 0.35), (2978, 2994, 'sponsor', 0.97), (2994, 3024, 'sponsor', 0.96),
                                   (3024, 3056, 'ad', 0.9), (3042, 3082, 'sponsor', 0.95)], 3600)
        self.assertEqual((cuts, maybe), ([(2946, 3082, 'ad')], []))
        # One sure line doesn't carry two unsure minutes after it.
        cuts, maybe = adfree.plan([(100, 110, 'sponsor', 0.95), (111, 231, 'promo', 0.4)], 3600)
        self.assertEqual((cuts, maybe), ([], [(100, 231, 'sponsor')]))

    def test_a_long_break_of_several_ads_is_cut(self):
        cuts, _ = adfree.plan([(600 + i * 120, 720 + i * 120, 'ad', 0.9) for i in range(3)], 3600)
        self.assertEqual(cuts, [(600, 960, 'ad')])

    def test_cutting_too_much_cuts_nothing(self):
        cuts, maybe = adfree.plan([(i * 200, i * 200 + 150, 'ad', 0.95) for i in range(6)], 1200)
        self.assertEqual(cuts, [])
        self.assertEqual(len(maybe), 6)

    def test_times_in_the_copy(self):
        cuts = [(100, 160, 'ad'), (300, 330, 'ad')]
        self.assertEqual(adfree.to_clean(cuts, 50), 50)
        self.assertEqual(adfree.to_clean(cuts, 130), 100)        # inside a cut: where it was
        self.assertEqual(adfree.to_clean(cuts, 400), 310)

    def test_reply_parsing(self):
        reply = '<think>{"not": "this"}</think>Sure! ```json\n{"ads": [{"first": 1, "last": 2}], "summary": "x {y}"}\n```'
        self.assertEqual(adfree.parse_reply(reply)['ads'], [{'first': 1, 'last': 2}])
        with self.assertRaises(ValueError):
            adfree.parse_reply('no json here')


VTT = b"""WEBVTT

00:00:00.000 --> 00:00:10.000
Welcome to the Pear Trolley Hour.

00:00:10.000 --> 00:00:20.000
This episode is brought to you by Parsnip Post.

00:00:20.000 --> 00:00:30.000
Use code TROLLEY at checkout for free shipping.

00:00:30.000 --> 00:00:40.000
Back to the trolley. The brakes are next.

00:00:40.000 --> 00:00:50.000
That's all for today.
"""


class ReadEpisodeTest(unittest.TestCase):
    """read_episode: any way of reaching a model, the same reading."""
    def test_ask_hook_windows_and_chapter_ownership(self):
        lines = [(i * 5.0, 'line %d' % i) for i in range(720)]         # an hour
        cfg = adfree.Config({})                                        # no URL: the hook is the model
        asked = []
        def ask(system, user):
            asked.append(user)
            if system == adfree.SUMMARY_PROMPT:
                return 'All of it.'
            nums = [int(x) for x in __import__('re').findall(r'^\[(\d+)\]', user, __import__('re').M)]
            # Every window names a chapter at its first line, one 30 lines in, and the same topic at line 300.
            ch = [{'line': nums[0], 'title': 'first'}, {'line': nums[30], 'title': 'w%d' % len(asked)}]
            if 300 in nums:
                ch.append({'line': 300, 'title': 'shared'})
            ads = [{'first': 400, 'last': 410, 'kind': 'sponsor', 'name': 'Acme', 'sure': 0.9}] if 400 in nums else []
            return json.dumps({'ads': ads, 'chapters': ch, 'summary': 's', 'description': 'clean'})
        r = adfree.read_episode(cfg, lines, 3600.0, ask=ask, description='feed text')
        parts = adfree.windows(lines, cfg.llm_chunk_minutes)
        self.assertEqual(r['parts'], len(parts))
        self.assertIn('feed text', asked[0])
        self.assertFalse(any('feed text' in u for u in asked[1:]))
        self.assertIn('main topic changes', asked[1])
        times = [t for t, _, _ in r['chapters']]
        self.assertEqual(times.count(1500.0), 1)                       # the shared topic once
        self.assertEqual(len(times), len(set(times)))
        self.assertTrue(all(t == 0 or t not in [lines[lo][0] for lo, _ in parts] for t in times))
        self.assertIn((2000.0, 2055.0, 'sponsor', 0.9, 'Acme'), r['ads'])   # ends where line 411 starts
        self.assertEqual((r['summary'], r['description']), ('All of it.', 'clean'))


class ChunkTest(unittest.TestCase):
    """Long episodes go to the model in overlapping windows; speech-to-text goes in pieces."""
    def setUp(self):
        self.lines = [(i * 5.0, 'line %d' % i) for i in range(2400)]       # 3 h 20 min, a line every 5 s
        self.total = 12000.0

    def test_windows_overlap_by_more_than_the_longest_ad(self):
        parts = adfree.windows(self.lines, 20)
        self.assertEqual(parts[0][0], 0)
        self.assertEqual(parts[-1][1], len(self.lines))
        for (a, b), (c, d) in zip(parts, parts[1:]):
            self.assertLess(c, b)
            self.assertGreaterEqual(self.lines[b - 1][0] - self.lines[c][0], adfree.MAX_AD)
        self.assertTrue(all(self.lines[b - 1][0] - self.lines[a][0] < 20 * 60 for a, b in parts))
        self.assertEqual(adfree.windows(self.lines[:200], 20), [(0, 200)])   # short episodes: one request

    def test_chunked_pass_uses_episode_line_numbers(self):
        cfg = adfree.Config({'BROOKSTREAM_LLM_URL': 'http://model.invalid/v1'})
        calls = []
        def chat(c, system, user, timeout=900):
            calls.append((system, user))
            if system == adfree.SUMMARY_PROMPT:
                return 'The whole episode.'
            nums = [int(x) for x in __import__('re').findall(r'^\[(\d+)\]', user, __import__('re').M)]
            ads = [{'first': 2000, 'last': 2005, 'kind': 'sponsor', 'sure': 0.9}] if 2000 in nums else []
            return json.dumps({'ads': ads, 'chapters': [{'line': nums[0], 'title': 'Start'},
                                                        {'line': nums[10], 'title': 'Part %d' % len(calls)}],
                               'summary': 'part %d' % len(calls)})
        old = adfree.chat
        adfree.chat = chat
        try:
            ads, chapters, summary, how = adfree.find_ads(cfg, self.lines, self.total)
        finally:
            adfree.chat = old
        windows = adfree.windows(self.lines, 20)
        self.assertEqual(len(calls), len(windows) + 1)
        self.assertIn('Part 2 of %d' % len(windows), calls[1][1])
        self.assertTrue(all(len(u) < 20000 for _, u in calls))       # each request stays small
        # The ad seen in two overlapping windows is the same range in the episode.
        self.assertEqual({(s, e) for s, e, _, _ in ads}, {(10000.0, 10030.0)})
        cuts, _ = adfree.plan(ads, self.total)
        self.assertEqual(cuts, [(10000.0, 10030.0, 'sponsor')])
        self.assertEqual(chapters[0], (0.0, 'Start'))      # later windows' first lines are not chapters
        self.assertNotIn('Start', [n for _, n in chapters[1:]])
        self.assertEqual(summary, 'The whole episode.')

    def test_an_unreadable_part_leaves_its_ads_in(self):
        cfg = adfree.Config({'BROOKSTREAM_LLM_URL': 'http://model.invalid/v1'})
        def chat(c, system, user, timeout=900):
            if 'Part 2 of' in user:
                return 'I ran out of room while thinking'
            return json.dumps({'ads': [], 'chapters': [], 'summary': 's'})
        old = adfree.chat
        adfree.chat = chat
        try:
            ads, _, summary, how = adfree.find_ads(cfg, self.lines, self.total)
            self.assertEqual(how, 'model, 1 of %d parts unread' % len(adfree.windows(self.lines, 20)))
            adfree.chat = lambda *a, **k: 'nothing'
            with self.assertRaises(ValueError):
                adfree.find_ads(cfg, self.lines, self.total)
        finally:
            adfree.chat = old

    @unittest.skipUnless(shutil.which('ffmpeg'), 'needs ffmpeg')
    def test_speech_to_text_in_pieces(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, 'long.mp3')
        tone(path, 70)
        sizes = []
        def piece(cfg, p):
            sizes.append(adfree.duration(p))
            return [(1.0, 2.5, 'hello')]
        old, adfree.WHISPER_PIECE = adfree.WHISPER_PIECE, 30
        oldp, adfree.whisper_piece = adfree.whisper_piece, piece
        try:
            segs = adfree.whisper_segments(adfree.Config({}), path, 70)
        finally:
            adfree.WHISPER_PIECE, adfree.whisper_piece = old, oldp
        self.assertEqual([(s, e) for s, e, _ in segs], [(1.0, 2.5), (31.0, 32.5), (61.0, 62.5)])
        self.assertEqual(len(sizes), 3)
        self.assertLess(max(sizes), 31)


class FakeServer:
    """What AdFree needs of the server: its folders and the records."""
    def __init__(self, folder):
        from brookstream_server.store import Store
        self.data = folder
        self.public = os.path.join(folder, 'public')
        self.store = Store(os.path.join(folder, 'records'))


@unittest.skipUnless(HAVE_FFMPEG, 'ffmpeg not installed')
class AdFreeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.audio = os.path.join(self.tmp, 'ep.mp3')
        tone(self.audio, 60)
        srv = FakeServer(os.path.join(self.tmp, 'data'))
        shows = os.path.join(srv.public, 'podcasts', 'shows')
        os.makedirs(shows)
        self.ep = {'id': 'abc123def456', 't': 'Episode 2', 'd': 1_900_000_000, 's': 60, 'u': 'file://' + self.audio,
                   'tr': 'https://example.com/2.vtt', 'tt': 'vtt'}
        catalog.write_json(os.path.join(shows, 'show1.json'), {'id': 'show1', 'eps': [self.ep]})
        self.srv = srv

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def fetch(self, url, timeout=30):
        if url.endswith('.vtt'):
            return VTT
        raise OSError('offline')

    def test_rules_cut_and_extras(self):
        cfg = adfree.Config({})
        a = adfree.AdFree(self.srv, cfg, self.fetch)
        self.assertEqual(a.queue(now=1_900_000_100), ['abc123def456'])       # the newest episode, ahead of time
        entry = a.process('abc123def456')
        self.assertEqual(entry['cuts'], [[10, 30, 'sponsor']])
        self.assertEqual(entry['f'], 1)
        self.assertAlmostEqual(entry['d'], 40, delta=1.5)
        self.assertEqual(entry['by'], 'rules')
        extras = json.load(open(os.path.join(self.srv.public, 'podcasts', 'adfree', 'abc123def456.extras.json')))
        self.assertEqual([l['t'] for l in extras['transcript']['lines']], [0, 10, 20])     # in the copy's time
        self.assertEqual(a.queue(now=1_900_000_100), [])                    # done

    def test_model_reply(self):
        cfg = adfree.Config({'BROOKSTREAM_LLM_URL': 'http://model.invalid/v1'})
        calls = []
        def chat(c, system, user, timeout=900):
            calls.append(user)
            return json.dumps({'ads': [{'first': 1, 'last': 2, 'kind': 'sponsor', 'sure': 0.95}],
                               'chapters': [{'line': 0, 'title': 'Hello'}, {'line': 3, 'title': 'Brakes'}],
                               'summary': 'About trolleys.'})
        old = adfree.chat
        adfree.chat = chat
        try:
            entry = adfree.AdFree(self.srv, cfg, self.fetch).process('abc123def456')
        finally:
            adfree.chat = old
        self.assertIn('[1] 0:10 This episode is brought to you by Parsnip Post.', calls[0])
        self.assertEqual(entry['cuts'], [[10, 30, 'sponsor']])
        extras = json.load(open(os.path.join(self.srv.public, 'podcasts', 'adfree', 'abc123def456.extras.json')))
        self.assertEqual(extras['chapters'], [{'t': 0, 'n': 'Hello'}, {'t': 10, 'n': 'Brakes'}])
        self.assertEqual(extras['summary'], 'About trolleys.')

    def test_points_and_cleaned_description_reach_the_extras(self):
        cfg = adfree.Config({'BROOKSTREAM_LLM_URL': 'http://model.invalid/v1'})
        self.ep['x'] = 'Trolleys explained. Sponsored by Parsnip Post: code TROLLEY.'
        catalog.write_json(os.path.join(self.srv.public, 'podcasts', 'shows', 'show1.json'), {'id': 'show1', 'eps': [self.ep]})
        calls = []
        def chat(c, system, user, timeout=900):
            calls.append(user)
            return json.dumps({'ads': [{'first': 1, 'last': 2, 'kind': 'sponsor', 'name': 'Parsnip Post', 'sure': 0.95}],
                               'chapters': [{'line': 0, 'title': 'Hello', 'points': ['Why trolleys']}, {'line': 3, 'title': 'Brakes'}],
                               'summary': 'About trolleys.', 'description': 'Trolleys explained.'})
        old = adfree.chat
        adfree.chat = chat
        try:
            adfree.AdFree(self.srv, cfg, self.fetch).process('abc123def456')
        finally:
            adfree.chat = old
        self.assertIn('code TROLLEY', calls[0])
        extras = json.load(open(os.path.join(self.srv.public, 'podcasts', 'adfree', 'abc123def456.extras.json')))
        self.assertEqual(extras['chapters'], [{'t': 0, 'n': 'Hello', 'p': ['Why trolleys']}, {'t': 10, 'n': 'Brakes'}])
        self.assertEqual(extras['description'], 'Trolleys explained.')

    def test_no_transcript_no_download(self):
        self.ep.pop('tr')
        catalog.write_json(os.path.join(self.srv.public, 'podcasts', 'shows', 'show1.json'), {'id': 'show1', 'eps': [self.ep]})
        os.remove(self.audio)                     # would fail if it were downloaded
        entry = adfree.AdFree(self.srv, adfree.Config({}), self.fetch).process('abc123def456')
        self.assertEqual((entry['f'], entry['none']), (0, 'no transcript'))

    def test_a_publisher_transcript_that_does_not_line_up_is_not_used(self):
        # Made before ads were inserted: it ends minutes before the downloaded audio does.
        late = b'WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nHello.\n\n00:00:02.000 --> 00:00:03.000\nBye.\n'
        fetch = lambda url, timeout=30: late
        entry = adfree.AdFree(self.srv, adfree.Config({}), fetch).process('abc123def456')
        self.assertEqual((entry['f'], entry['none']), (0, 'no transcript'))

    def test_addons_transcribe_ask_and_hear_back(self):
        """With speech-to-text the download is transcribed even when the publisher has a transcript, and a
        setup's add-ons can bring their own speech-to-text, model and records."""
        from brookstream_server.addons import Addons
        seen = {}

        class Mine(Addons):
            def transcribe(self, ep, path, total, urgent):
                seen['transcribe'] = (ep['id'], round(total), urgent)
                return [(0.0, 4.0, 'Speaker 1: Welcome to the'), (4.5, 9.0, 'Pear Trolley Hour.'),
                        (10.0, 19.0, 'Parsnip Post sponsors this episode.'), (20.0, 29.0, 'Code TROLLEY.'),
                        (30.0, 40.0, 'Back to the brakes.')]

            def ask(self, ep, urgent):
                def ask(system, user):
                    seen['user'] = user
                    return json.dumps({'ads': [{'first': 1, 'last': 2, 'kind': 'sponsor', 'sure': 0.9}], 'chapters': []})
                return ask

            def record(self, key):
                return {'data': {'progress': {'abc123def456': [5, 60, 0, time.time(), 'show1']}}} if key == 'progress' else None

            def found(self, ep, entry, extras, read):
                seen['found'] = (ep['show'], entry['cuts'], read['how'])

        a = adfree.AdFree(self.srv, adfree.Config({}), self.fetch, Mine())
        self.assertEqual(a.playing(), ['abc123def456'])
        entry = a.process('abc123def456', urgent=True)
        self.assertEqual(seen['transcribe'], ('abc123def456', 60, True))
        self.assertIn('[0] 0:00 Welcome to the Pear Trolley Hour.', seen['user'])       # phrases joined, "Speaker 1:" gone
        self.assertEqual(entry['cuts'], [[10, 30, 'sponsor']])
        self.assertEqual(seen['found'], ('show1', [[10, 30, 'sponsor']], 'model'))

    def test_later_waits_without_using_a_try_and_keeps_the_transcript(self):
        from brookstream_server.addons import Addons, Later
        calls = {'transcribe': 0, 'ask': 0}

        class Asleep(Addons):
            awake = False

            def transcribe(self, ep, path, total, urgent):
                calls['transcribe'] += 1
                return [(0.0, 9.0, 'Welcome.'), (10.0, 29.0, 'Parsnip Post sponsors this. Code TROLLEY.'), (30.0, 40.0, 'Back.')]

            def ask(self, ep, urgent):
                def ask(system, user):
                    calls['ask'] += 1
                    if not self.awake:
                        raise Later('the model is asleep')
                    return json.dumps({'ads': [{'first': 1, 'last': 1, 'kind': 'sponsor', 'sure': 0.9}], 'chapters': []})
                return ask

        addons = Asleep()
        a = adfree.AdFree(self.srv, adfree.Config({}), self.fetch, addons)
        self.assertIsNone(a.process('abc123def456'))
        state = json.load(open(a.state_path))['abc123def456']
        self.assertEqual(state['tries'], 0)                                   # not a failure
        self.assertEqual(a.queue(now=state['failed_at'] + 60), [])            # waits...
        self.assertEqual(a.queue(now=state['failed_at'] + adfree.RETRY + 1), ['abc123def456'])
        addons.awake = True
        entry = a.process('abc123def456')
        self.assertEqual(entry['cuts'], [[10, 30, 'sponsor']])
        self.assertEqual(calls['transcribe'], 1)                              # the transcript was kept
        log = [json.loads(l) for l in open(a.log_path)]
        self.assertEqual([r['outcome'] for r in log], ['later', 'done'])
        self.assertTrue({'download', 'transcribe', 'read', 'cut'} <= set(log[1]['secs']))
        self.assertFalse(os.listdir(a.words))                                 # done: no longer kept

    def test_ahead_hours_listened_shows_and_tidy(self):
        now = 1_900_000_100
        hour = time.localtime(now).tm_hour
        cfg = adfree.Config({'BROOKSTREAM_ADFREE_HOURS': '%d-%d' % ((hour + 1) % 24, (hour + 2) % 24)})
        self.assertEqual(adfree.AdFree(self.srv, cfg, self.fetch).queue(now=now), [])          # not now
        cfg = adfree.Config({'BROOKSTREAM_ADFREE_AHEAD_SHOWS': 'listened'})
        a = adfree.AdFree(self.srv, cfg, self.fetch)
        self.assertEqual(a.queue(now=now), [])                                # a show nobody listens to
        heard = {'e1': [400, 600, 0, now - 86400, 'show1'], 'e2': [0, 600, 1, now - 2 * 86400, 'show1']}
        self.srv.store.write('progress', {'progress': heard}, '2')
        self.assertEqual(a.queue(now=now), ['abc123def456'])
        a.process('abc123def456')
        self.assertTrue(os.path.exists(os.path.join(a.folder, 'abc123def456.mp3')))
        heard['abc123def456'] = [60, 60, 1, now, 'show1']                     # finished...
        self.srv.store.write('progress', {'progress': heard}, '3')
        self.assertEqual(a.tidy(now=now + 86400), [])
        self.assertEqual(a.tidy(now=now + 4 * 86400), ['abc123def456'])      # ...days ago: the copy goes
        old_work = os.path.join(a.folder, '.work-crashed')
        os.makedirs(old_work)
        a.tidy(now=time.time() + 7 * 3600)                                   # a crash's work folder goes
        self.assertFalse(os.path.exists(old_work))
        self.assertFalse(os.path.exists(os.path.join(a.folder, 'abc123def456.mp3')))
        self.assertNotIn('abc123def456', a.index()['eps'])
        self.assertEqual(a.queue(now=now), [])                                # and isn't made again

    def test_requests_and_playing_come_first(self):
        a = adfree.AdFree(self.srv, adfree.Config({'BROOKSTREAM_ADFREE_AHEAD': '0'}), self.fetch)
        self.assertEqual(a.queue(now=1_900_000_100), [])
        self.srv.store.write('adfree-requests', {'requests': {'abc123def456': 1_900_000_000}}, '1')
        self.assertEqual(a.queue(now=1_900_000_100), ['abc123def456'])


class TmdbFake:
    """Canned TMDB answers for a tiny catalogue."""
    def __call__(self, url, headers):
        path = url.split('/3', 1)[1].split('?')[0]
        if path.startswith('/watch/providers/'):
            return {'results': [{'provider_id': 8, 'provider_name': 'Netflix'},
                                {'provider_id': 1, 'provider_name': 'Netflix Amazon Channel'},
                                {'provider_id': 15, 'provider_name': 'Hulu'}]}
        if path.startswith('/discover/'):
            if 'with_watch_providers=8' in url and '/movie' in path:
                return {'total_pages': 1, 'results': [{'id': 11}]}
            if 'with_watch_providers' not in url and '/movie' in path:
                return {'total_pages': 1, 'results': [{'id': 11}, {'id': 12}]}
            return {'total_pages': 1, 'results': []}
        if path == '/movie/11':
            return {'title': 'Pear Trolley: The Movie', 'release_date': '2024-05-01', 'genres': [{'name': 'Comedy'}],
                    'external_ids': {'imdb_id': 'tt9999991'}, 'popularity': 50, 'vote_average': 7.2, 'runtime': 95,
                    'poster_path': '/p.jpg', 'credits': {'cast': [{'name': 'A. Actor'}], 'crew': [{'job': 'Director', 'name': 'D. Rector'}]},
                    'videos': {'results': [{'site': 'YouTube', 'type': 'Trailer', 'key': 'yt1', 'official': True}]},
                    'watch/providers': {'results': {'US': {'flatrate': [{'provider_id': 8, 'provider_name': 'Netflix'}]}}},
                    'release_dates': {'results': [{'iso_3166_1': 'US', 'release_dates': [{'certification': 'PG'}]}]}}
        if path == '/movie/12':
            return {'title': 'Elsewhere', 'release_date': '2020-01-01', 'popularity': 10,
                    'watch/providers': {'results': {'US': {'flatrate': [{'provider_id': 99, 'provider_name': 'Other+'}], 'rent': [{}]}}}}
        if path == '/search/multi':
            return {'results': [{'media_type': 'movie', 'id': 11}, {'media_type': 'person', 'id': 5}]}
        raise urllib.error.HTTPError(url, 404, 'nope', {}, io.BytesIO())


class WatchTest(unittest.TestCase):
    def test_build_and_search(self):
        with tempfile.TemporaryDirectory() as data:
            import gzip
            files = {'title.ratings.tsv.gz': gzip.compress(b'tconst\taverageRating\tnumVotes\ntt9999991\t7.9\t12345\n'),
                     'oscars.csv': b'Class\tCanonicalCategory\tFilmId\tWinner\n'
                                   b'Title\tBEST PICTURE\ttt9999991\tTrue\nActing\tDIRECTING\ttt9999991\tFalse\n'}
            c = watch.Catalogue(data, {'BROOKSTREAM_TMDB_KEY': 'k', 'BROOKSTREAM_WATCH_SERVICES': 'netflix,hulu',
                                       'BROOKSTREAM_WATCH_AWARDS': 'oscars'}, TmdbFake(),
                                data_opener=lambda url: files[url.rsplit('/', 1)[1]])
            self.assertEqual(c.build(), 2)
            out = json.load(open(os.path.join(data, 'public', 'watch', 'watch.json')))
            self.assertEqual([s['key'] for s in out['services']], ['netflix', 'hulu'])
            movie, other = out['titles']
            self.assertEqual((movie['id'], movie['services'], movie['rated'], movie['trailer'], movie['by']),
                             ('m11', ['netflix'], 'PG', 'yt1', ['D. Rector']))
            self.assertEqual((other['services'], other['elsewhere']), ([], ['Other+', 'Rent or buy']))
            self.assertIn('TMDB', out['attribution'])
            self.assertEqual((movie.get('imdbRating'), movie.get('imdbVotes'), movie.get('awards')),
                             (7.9, 12345, ['Oscar: Best Picture', 'Oscar nominee: Best Director']))
            self.assertEqual([t['id'] for t in c.search('pear')], ['m11'])


@unittest.skipUnless(HAVE_FFMPEG, 'ffmpeg not installed')
class MediaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        j = lambda *p: os.path.join(self.tmp, *p)
        for d in ('books/Jane Author - A Long Walk', 'music/The Pears/First Album', 'movies/Trolley Days (2019) [tt1234567]',
                  'shows/Garden Hour/Season 1', 'data'):
            os.makedirs(j(d))
        tone(j('books/Jane Author - A Long Walk/01.mp3'), 2)
        tone(j('books/Jane Author - A Long Walk/02.mp3'), 3)
        tone(j('music/The Pears/First Album/02 Second.mp3'), 1)
        tone(j('music/The Pears/First Album/01 First.mp3'), 1)
        open(j('music/The Pears/First Album/cover.jpg'), 'wb').write(b'\xff\xd8 jpeg')
        tone(j('movies/Trolley Days (2019) [tt1234567]/movie.mp4'), 1)
        tone(j('shows/Garden Hour/Season 1/Garden.Hour.S01E02.Weeds.mkv'), 1)
        tone(j('shows/Garden Hour/Season 1/Garden.Hour.S01E01.Seeds.mkv'), 1)
        self.env = {'BROOKSTREAM_' + k.upper(): j(k) for k in ('books', 'music', 'movies', 'shows')}

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_library(self):
        lib = media.Library(os.path.join(self.tmp, 'data'), self.env)
        self.assertEqual(lib.scan(), {'books': 1, 'albums': 1, 'video': 2})
        book = lib.books_json('http://h/media')['books'][0]
        self.assertEqual((book['title'], book['author'], book['secs'], len(book['parts'])), ('A Long Walk', 'Jane Author', 5, 2))
        self.assertTrue(book['parts'][0]['url'].startswith('http://h/media/file/p'))
        album = lib.albums_json('http://h/media', 'second')['albums'][0]
        self.assertEqual((album['name'], album['artist'], album['art'][:17]), ('First Album', 'The Pears', 'http://h/media/ar'))
        tracks = lib.album_json('http://h/media', album['id'])['tracks']
        self.assertEqual([t['name'] for t in tracks], ['01 First', '02 Second'])
        items = {i['type']: i for i in lib.video_json('http://h/media')['items']}
        self.assertEqual((items['movie']['name'], items['movie']['year'], items['movie']['imdb']), ('Trolley Days', 2019, 'tt1234567'))
        eps = lib.episodes_json('http://h/media', items['show']['id'])['episodes']
        self.assertEqual([(e['season'], e['episode'], e['name']) for e in eps], [(1, 1, 'Seeds'), (1, 2, 'Weeds')])
        self.assertEqual(lib.albums_json('x', 'nothing-like-this'), {'albums': []})

    def test_a_failing_tmdb_leaves_the_library_listed(self):
        class Refused:
            def lookup(self, *a):
                raise OSError('HTTP Error 401: Unauthorized')
        lib = media.Library(os.path.join(self.tmp, 'data'), self.env, Refused())
        self.assertEqual(lib.scan()['video'], 2)


class BackupTest(unittest.TestCase):
    def test_round_trip_and_safety(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            os.makedirs(os.path.join(a, 'records'))
            open(os.path.join(a, 'records', 'progress.json'), 'w').write('{"data": {}}')
            open(os.path.join(a, 'shows.json'), 'w').write('{"shows": []}')
            open(os.path.join(a, 'secret.txt'), 'w').write('no')
            archive = os.path.join(b, 'x.tar.gz')
            open(archive, 'wb').write(backup.make(a))
            with tarfile.open(archive) as t:
                self.assertEqual(sorted(t.getnames()), ['records/progress.json', 'shows.json'])
            # A hostile archive: only the expected kinds of files come back.
            evil = os.path.join(b, 'evil.tar.gz')
            with tarfile.open(evil, 'w:gz') as t:
                for name in ('../outside.json', 'records/ok.json', 'bin/run.sh'):
                    info = tarfile.TarInfo(name)
                    info.size = 2
                    t.addfile(info, io.BytesIO(b'{}'))
            target = os.path.join(b, 'restore')
            self.assertEqual(backup.restore(target, evil), 1)
            self.assertTrue(os.path.exists(os.path.join(target, 'records', 'ok.json')))
            self.assertFalse(os.path.exists(os.path.join(b, 'outside.json')))
            # Nightly copies: the newest are kept.
            path = backup.nightly(a, keep=1)
            self.assertTrue(os.path.exists(path))


class HttpFeaturesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        web = os.path.join(self.tmp.name, 'web')
        os.makedirs(web)
        open(os.path.join(web, 'index.html'), 'w').write('<!doctype html><title>Brookstream</title>')
        self.server = Server(os.path.join(self.tmp.name, 'data'), token='secret', env={'BROOKSTREAM_ADFREE': 'off'}, web=web)
        self.httpd = self.server.serve('127.0.0.1', 0)
        self.base = 'http://127.0.0.1:%d' % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def get(self, path, token=None):
        req = urllib.request.Request(self.base + path, headers={'Authorization': 'Bearer ' + token} if token else {})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_web_backup_and_features(self):
        self.assertEqual(self.get('/')[1][:15], b'<!doctype html>')
        self.assertEqual(self.get('/server.py')[0], 404)              # only the player's own files
        features = json.loads(self.get('/api/ping')[1])['features']
        self.assertIn('web', features)
        self.assertNotIn('adfree', features)
        self.assertEqual(self.get('/api/backup')[0], 401)
        status, body = self.get('/api/backup', 'secret')
        self.assertEqual(status, 200)
        self.assertEqual(body[:2], b'\x1f\x8b')
        self.assertEqual(self.get('/media/books.json')[0], 404)        # no folders set



class AddonLoadTest(unittest.TestCase):
    def test_from_the_data_folder(self):
        from brookstream_server import addons
        with tempfile.TemporaryDirectory() as data:
            os.makedirs(os.path.join(data, 'addons'))
            with open(os.path.join(data, 'addons', 'myhouse_test_addon.py'), 'w') as f:
                f.write('from brookstream_server.addons import Addons\nclass MyHouse(Addons):\n    def record(self, key):\n        return {"data": {"k": key}}\n')
            got = addons.load('myhouse_test_addon:MyHouse', data)
            self.assertEqual(got.record('progress'), {'data': {'k': 'progress'}})
            self.assertEqual(type(addons.load('', data)), addons.Addons)

if __name__ == '__main__':
    unittest.main()
