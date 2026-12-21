import json
import tempfile
import time
import unittest
from datetime import datetime
from xml.etree import ElementTree as ET

from brookstream_server.studio import Studio, turns
from brookstream_server.studio_http import rss
from brookstream_server.studio_audio import sentences


class Fake:
    models = ['local']
    voices = ['One', 'Two']

    def write(self, model, system, user):
        self.inputs = json.loads(user)
        return json.dumps(dict(title='Morning', description='Summary', script='A: Hello.\nB: Welcome.'))

    def render(self, show, lines, path):
        self.lines = lines
        path.write_bytes(b'audio')
        return 42

    def news(self):
        return [{'outlet':'Example','title':'Snow on the mountain','url':'https://example.org'}]

    def passages(self, rows):
        return rows


class StudioTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.fake = Fake()
        self.studio = Studio(directory.name, self.fake)
        self.addCleanup(self.studio.worker.shutdown)

    def show(self, profile='Meditation', schedule='Manual'):
        return self.studio.update(dict(action='show', title='Tea & Roses', profile=profile, schedule=schedule,
                                       speakers=2, voice='One', second='Two'))['id']

    def wait(self):
        self.studio.worker.submit(lambda: None).result(timeout=3)
        return self.studio.library()['shows'][0]

    def test_sunday_skips_empty_week_and_ignores_expired_passages(self):
        self.show('Book Club','Sunday 09:00')
        sunday = datetime(2026,12,27,9)
        row = dict(id='part',book='An example',bookId='example',part=1,chapter='Two',start=5,end=66,
                   excerpt='A bird flew by.',at=int(time.time())-8*86400)
        self.studio.record({'segments':[row]})
        self.studio.schedule(sunday)
        self.assertEqual(self.wait()['episodes'],[])
        row.update(at=int(time.time()))
        self.studio.record({'segments':[row,row]})
        self.studio.schedule(sunday.replace(hour=8))
        self.assertEqual(self.wait()['episodes'],[])
        self.studio.schedule(sunday)
        self.assertEqual(len(self.wait()['episodes']),1)
        self.assertEqual(len(self.fake.inputs['listening']),1)
        self.studio.schedule(sunday)
        self.assertEqual(len(self.wait()['episodes']),1)

    def test_daily_edits_keep_feed_id_and_do_not_duplicate(self):
        sid = self.show('News','Daily 07:00')
        now = datetime(2026,12,21,7)
        self.studio.schedule(now.replace(hour=6))
        self.assertEqual(self.wait()['episodes'],[])
        self.studio.schedule(now)
        ep = self.wait()['episodes'][0]
        self.assertEqual(self.fake.lines, [(0,'Hello.'),(1,'Welcome.')])
        self.assertEqual(ep['sources'],self.fake.news())
        self.studio.update(dict(action='episode',showId=sid,id=ep['id'],mode='Verbatim',script='A: Revised.'))
        show = self.wait()
        self.studio.schedule(now)
        self.assertEqual(len(self.wait()['episodes']),1)
        self.assertEqual(self.fake.lines,[(0,'Revised.')])
        feed = ET.fromstring(rss(show,'https://example.org', self.studio.root))
        self.assertEqual(feed.findtext('channel/title'),'Tea & Roses')
        self.assertEqual(feed.findtext('channel/item/guid'),ep['id'])
        self.assertNotIn(ep['audio'],feed.find('channel/item/enclosure').get('url'))

    def test_early_draft_and_plain_script(self):
        sid = self.show()
        self.studio.update(dict(action='episode',showId=sid,outline='Slow walk'))
        self.assertEqual(self.wait()['episodes'][0]['title'],'Morning')
        self.assertEqual(self.fake.inputs['outline'],'Slow walk')
        self.assertEqual(turns('First.\nSecond.',2),[(0,'First.'),(1,'Second.')])
        self.assertEqual(turns('A: First.\nB: Second.',1),[(0,'First.'),(0,'Second.')])

    def test_library_lists_voice_names_for_a_mapping_provider(self):
        self.fake.voices = {'One': 'voice-one', 'Two': 'voice-two'}
        library = json.loads(json.dumps(self.studio.library()))
        self.assertEqual(library['voices'], ['One', 'Two'])
        self.assertEqual(library['models'], ['local'])

    def test_short_sentences_and_initials_stay_joined(self):
        self.assertEqual(sentences('A poem by T. S. Eliot. Rest now.'), ['A poem by T. S. Eliot. Rest now.'])
        self.assertEqual(sentences('Hey. You made it to the end of another day. Good night.'),
                         ['Hey. You made it to the end of another day. Good night.'])
        self.assertEqual(sentences('Breathe in slowly now. Let the shoulders drop a little.'),
                         ['Breathe in slowly now.', 'Let the shoulders drop a little.'])

    def test_headings_become_chapters_not_speech(self):
        self.assertEqual(turns('## Opening\nA: Hello.\n## Weather\nB: Rain.', 2),
                         [(-1,'Opening'),(0,'Hello.'),(-1,'Weather'),(1,'Rain.')])
        self.fake.render = lambda show, lines, path: (path.write_bytes(b'a'), (9, [{'start':0,'title':'Opening'}]))[1]
        sid = self.show()
        self.studio.update(dict(action='episode',showId=sid,script='## Opening\nHello.',mode='Verbatim'))
        ep = self.wait()['episodes'][0]
        self.assertEqual((ep['seconds'], ep['chapters']), (9, [{'start':0,'title':'Opening'}]))

    def test_news_text_is_used_but_not_kept(self):
        self.fake.news = lambda: [{'outlet':'Example','title':'Snow','url':'https://example.org','text':'Long article'}]
        self.show('News','Daily 07:00')
        self.studio.schedule(datetime(2026,12,21,7))
        ep = self.wait()['episodes'][0]
        self.assertEqual(self.fake.inputs['headlines'][0]['text'], 'Long article')
        self.assertNotIn('text', ep['sources'][0])

    def test_news_episode_needs_no_starting_point(self):
        sid = self.show('News')
        self.studio.update(dict(action='episode', showId=sid))
        self.assertEqual(self.wait()['episodes'][0]['title'], 'Morning')
        with self.assertRaises(ValueError):
            self.studio.update(dict(action='episode', showId=self.show()))

    def test_manual_and_disabled_club(self):
        self.show()
        self.studio.record({'segments':[{}]})
        self.studio.schedule(datetime(2026,12,27,10))
        self.assertEqual(self.wait()['episodes'],[])
        self.assertFalse(self.studio.heard.exists())
        with self.assertRaises(ValueError):
            self.studio.update(dict(action='show',title='A',voice='Unknown'))

    def test_failed_render_leaves_previous_audio_available(self):
        sid=self.show()
        self.studio.update(dict(action='episode',showId=sid,script='First',mode='Verbatim'))
        ep=self.wait()['episodes'][0]
        def fail(*args):
            raise RuntimeError('sensitive input')
        self.fake.render=fail
        self.studio.update(dict(action='episode',showId=sid,id=ep['id'],script='Change',mode='Verbatim'))
        failed=self.wait()['episodes'][0]
        self.assertEqual(failed['audio'],ep['audio'])
        self.assertNotIn('sensitive',failed['error'])
        self.assertFalse(failed['busy'])
