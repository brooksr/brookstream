import hashlib
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from brookstream_server import catalog
from brookstream_server.app import Server

FEED = open(os.path.join(os.path.dirname(__file__), 'fixtures', 'feed.xml'), 'rb').read()
FEED_URL = 'https://example.com/feed.xml'


def fake_fetch(url, timeout=30):
    if url == FEED_URL:
        return FEED
    if url.endswith('.jpg'):
        return b'\xff\xd8 not really a jpeg'
    raise OSError('offline: ' + url)


class CatalogTest(unittest.TestCase):
    def test_parse(self):
        feed = catalog.parse(FEED)
        self.assertEqual(feed['title'], 'The Pear Trolley Hour')
        self.assertEqual([e['t'] for e in feed['eps']], ['Episode 2: Brakes', 'Episode 1: Wheels'])
        two, one = feed['eps']
        self.assertEqual(two['id'], hashlib.sha1(b'pear-2').hexdigest()[:12])          # guid
        self.assertEqual(one['id'], hashlib.sha1(b'https://example.com/1.mp3').hexdigest()[:12])   # no guid: the URL
        self.assertEqual(two['s'], 3723)
        self.assertEqual(one['s'], 3723)
        self.assertEqual(two['x'], 'All about brakes.')
        self.assertEqual((two['tt'], two['tr']), ('vtt', 'https://example.com/2.vtt'))
        self.assertEqual(two['c'], 'https://example.com/2.json')

    def test_build(self):
        with tempfile.TemporaryDirectory() as out:
            n = catalog.build([{'feed': FEED_URL, 'category': 'Fiction'}, {'feed': FEED_URL}, {'feed': 'ftp://x'},
                               {'feed': 'https://example.com/broken.xml', 'id': 'gone'}], out, fake_fetch)
            self.assertEqual(n, 1)                      # a duplicate, a bad URL and a failing feed with no old file
            index = json.load(open(os.path.join(out, 'podcasts.json')))
            show = index['shows'][0]
            self.assertEqual(show['id'], catalog.show_id(FEED_URL))
            self.assertEqual((show['title'], show['category'], show['art']), ('The Pear Trolley Hour', 'Fiction', 'art/%s.jpg' % show['id']))
            self.assertEqual(show['image'], 'https://example.com/art/600x600bb.jpg')
            self.assertEqual(len(show['eps']), 2)
            full = json.load(open(os.path.join(out, 'shows', show['id'] + '.json')))
            self.assertEqual(full['eps'][0]['x'], 'All about brakes.')
            self.assertEqual(json.load(open(os.path.join(out, 'adfree', 'index.json'))), {'eps': {}})
            # Add-ons see each show's episodes before they're written.
            from brookstream_server.addons import Addons

            class Mark(Addons):
                def episodes(self, show, eps, out):
                    eps[0]['e'] = 1
                    return eps
            catalog.build([{'feed': FEED_URL, 'id3chapters': True}], out, fake_fetch, addons=Mark())
            self.assertEqual(json.load(open(os.path.join(out, 'shows', show['id'] + '.json')))['eps'][0]['e'], 1)
            row = json.load(open(os.path.join(out, 'podcasts.json')))['shows'][0]
            self.assertEqual((row['eps'][0]['e'], row['id3chapters']), (1, True))    # the app reads ID3 chapters itself
            # Unfollowed shows' files go.
            catalog.build([], out, fake_fetch)
            self.assertFalse(os.path.exists(os.path.join(out, 'shows', show['id'] + '.json')))


class YoutubeTest(unittest.TestCase):
    CHANNEL = 'UCpeartrolley01'
    ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015"
      xmlns:media="http://search.yahoo.com/mrss/">
     <entry><yt:videoId>vidbrakes01</yt:videoId><title>Pear Trolley Hour - Brakes and Brake Shoes (full episode)</title>
      <link href="https://www.youtube.com/watch?v=vidbrakes01"/><published>2025-12-02T12:00:00+00:00</published>
      <media:group><media:description>Brakes.</media:description><media:community><media:statistics views="10"/></media:community></media:group></entry>
     <entry><yt:videoId>vidbonus001</yt:videoId><title>Bonus: the depot tour</title>
      <link href="https://www.youtube.com/watch?v=vidbonus001"/><published>2025-12-03T12:00:00+00:00</published>
      <media:group><media:description>A walk round.</media:description><media:community><media:statistics views="4"/></media:community></media:group></entry>
     <entry><yt:videoId>vidshort001</yt:videoId><title>Short</title>
      <link href="https://www.youtube.com/shorts/vidshort001"/><published>2025-12-03T13:00:00+00:00</published></entry>
     <entry><yt:videoId>vidlater001</yt:videoId><title>Live next week</title>
      <link href="https://www.youtube.com/watch?v=vidlater001"/><published>2025-12-04T12:00:00+00:00</published>
      <media:group><media:community><media:statistics views="0"/></media:community></media:group></entry>
    </feed>"""

    def test_videos_match_episodes_and_only_lists_the_rest(self):
        from brookstream_server import youtube

        def fetch(url, timeout=30):
            if 'channel_id=' + self.CHANNEL in url:
                return self.ATOM
            return fake_fetch(url, timeout)

        page = lambda vid: b'"isUpcoming":true' if vid == 'vidlater001' else b''
        eps = catalog.parse(FEED)['eps']
        eps[0]['t'] = 'Episode 2: Brakes and brake shoes'
        with tempfile.TemporaryDirectory() as out:
            show = {'id': 'pear', 'youtube': {'channel': self.CHANNEL, 'only': True}}
            got = youtube.videos(show, [dict(e) for e in eps], out, fetch, catalog.ep_id, catalog.text, page)
            self.assertEqual(next(e for e in got if e['t'].startswith('Episode 2'))['v'], 'vidbrakes01')
            extra = [e for e in got if e.get('yt')]
            self.assertEqual([(e['v'], e['u']) for e in extra], [('vidbonus001', '')])   # no Short, nothing not yet aired
            self.assertEqual(len(json.load(open(os.path.join(out, 'youtube', 'pear.json')))), 2)
            # Without "only", just the matches; with no channel, nothing changes.
            show['youtube']['only'] = False
            self.assertFalse(any(e.get('yt') for e in youtube.videos(show, [dict(e) for e in eps], out, fetch, catalog.ep_id, catalog.text, page)))
            self.assertEqual(youtube.videos({'id': 'x'}, eps, out, fetch, catalog.ep_id, catalog.text), eps)


class HttpTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.server = Server(self.tmp.name, token='secret', fetcher=fake_fetch)
        self.httpd = self.server.serve('127.0.0.1', 0)
        self.base = 'http://127.0.0.1:%d' % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def call(self, path, method='GET', body=None, token='secret', headers=None):
        req = urllib.request.Request(self.base + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers=dict(headers or {}, **({'Authorization': 'Bearer ' + token} if token else {})))
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def test_ping_needs_no_token(self):
        code, body, _ = self.call('/api/ping', token='')
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)['name'], 'brookstream')

    def test_records(self):
        self.assertEqual(self.call('/api/records/progress', token='')[0], 401)
        self.assertEqual(self.call('/api/records/progress', token='wrong')[0], 401)
        self.assertEqual(self.call('/api/records/progress')[0], 404)
        data = {'progress': {'abc': [10, 100, 0, 1, 'show', 0]}}
        self.assertEqual(self.call('/api/records/progress', 'PUT', {'data': data, 'summary': '1'})[0], 200)
        code, body, _ = self.call('/api/records/progress')
        self.assertEqual((code, json.loads(body)['data']), (200, data))
        self.assertEqual(self.call('/api/records/../etc', 'PUT', {'data': {}})[0], 400)
        self.assertEqual(self.call('/api/records/x', 'PUT', {'data': [1]})[0], 400)

    def test_subscriptions_feed_the_catalog(self):
        self.call('/api/records/subscriptions', 'PUT', {'data': {'shows': [{'id': '12345', 'feed': FEED_URL, 'title': 'Pear'}]}})
        self.server.refresh()
        code, body, _ = self.call('/files/podcasts/podcasts.json', token='')
        self.assertEqual(code, 200)
        self.assertEqual([s['id'] for s in json.loads(body)['shows']], ['12345'])

    def test_the_browsers_subscriptions_are_followed_too(self):
        self.call('/api/records/subscriptions', 'PUT', {'data': {'shows': [{'id': '12345', 'feed': FEED_URL}]}})
        self.call('/api/records/subscriptions-browser', 'PUT', {'data': {'shows': [
            {'feed': FEED_URL}, {'feed': 'https://example.com/other.xml', 'title': 'Other'}]}})
        self.assertEqual([s['feed'] for s in self.server.shows()], [FEED_URL, 'https://example.com/other.xml'])   # once each
        self.assertTrue(self.server.wake.is_set())

    def test_fetch_for_the_browser_needs_the_token_and_a_public_address(self):
        self.assertEqual(self.call('/api/fetch?url=https://example.com/feed.xml', token='')[0], 401)
        for url in ('http://127.0.0.1:1/x', 'http://192.168.1.5/feed', 'file:///etc/passwd', 'http://localhost/'):
            code, body, _ = self.call('/api/fetch?url=' + urllib.parse.quote(url, safe=''))
            self.assertEqual(code, 400, url)
        from brookstream_server import app as app_mod
        with self.assertRaises(ValueError):          # a redirect into this network isn't followed
            app_mod._PublicRedirects().redirect_request(None, None, 302, '', {}, 'http://10.0.0.1/')

    def test_files_ranges_and_traversal(self):
        os.makedirs(os.path.join(self.server.public, 'podcasts'), exist_ok=True)
        with open(os.path.join(self.server.public, 'podcasts', 'a.mp3'), 'wb') as f:
            f.write(b'0123456789')
        code, body, h = self.call('/files/podcasts/a.mp3', headers={'Range': 'bytes=2-5'}, token='')
        self.assertEqual((code, body, h['Content-Range']), (206, b'2345', 'bytes 2-5/10'))
        self.assertEqual(self.call('/files/podcasts/a.mp3', headers={'Range': 'bytes=-3'}, token='')[1], b'789')
        self.assertEqual(self.call('/files/podcasts/a.mp3', headers={'Range': 'bytes=20-'}, token='')[0], 416)
        self.assertEqual(self.call('/files/../records/progress.json', token='')[0], 404)
        self.assertEqual(self.call('/files/%2e%2e/records/progress.json', token='')[0], 404)

    def test_a_gzipped_copy_goes_to_clients_that_take_it(self):
        import gzip
        import time as _time
        folder = os.path.join(self.server.public, 'watch')
        os.makedirs(folder, exist_ok=True)
        plain = os.path.join(folder, 'watch.json')
        with open(plain, 'w') as f:
            f.write('{"titles": []}')
        with open(plain + '.gz', 'wb') as f:
            f.write(gzip.compress(b'{"titles": []}'))
        code, body, h = self.call('/files/watch/watch.json', headers={'Accept-Encoding': 'gzip'}, token='')
        self.assertEqual((code, h['Content-Encoding'], gzip.decompress(body)), (200, 'gzip', b'{"titles": []}'))
        self.assertIn('application/json', h['Content-Type'])
        self.assertEqual(self.call('/files/watch/watch.json', token='')[1], b'{"titles": []}')       # no gzip asked for
        later = _time.time() + 5
        os.utime(plain, (later, later))                                                               # a newer list: not the old .gz
        self.assertIsNone(self.call('/files/watch/watch.json', headers={'Accept-Encoding': 'gzip'}, token='')[2]['Content-Encoding'])


if __name__ == '__main__':
    unittest.main()
