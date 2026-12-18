import hashlib
import json
import os
import tempfile
import threading
import unittest
import urllib.error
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
            # Unfollowed shows' files go.
            catalog.build([], out, fake_fetch)
            self.assertFalse(os.path.exists(os.path.join(out, 'shows', show['id'] + '.json')))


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


if __name__ == '__main__':
    unittest.main()
