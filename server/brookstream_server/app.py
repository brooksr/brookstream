"""The HTTP server.

  GET  /api/ping                 {"name": "brookstream", "version", "features": [...]} (no token needed)
  GET  /api/records/<key>        {"data": {...}, "summary", "at"}, or 404 when there's none yet
  PUT  /api/records/<key>        body {"data": {...}, "summary": "..."}
  POST /api/refresh              re-read the feeds now
  GET  /files/<path>             what the server publishes (podcasts/…), with byte ranges

With a token set, /api/ (except ping) needs "Authorization: Bearer <token>". Files are public to whoever can
reach the server: keep it on your home network or behind a VPN.
"""
import hmac
import json
import mimetypes
import os
import posixpath
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__, catalog
from .store import Store

MAX_BODY = 8 * 1024 * 1024


class Server:
    def __init__(self, data, token='', refresh_minutes=30, fetcher=catalog.fetch):
        self.data = os.path.abspath(data)
        self.public = os.path.join(self.data, 'public')
        self.store = Store(os.path.join(self.data, 'records'))
        self.token = token
        self.refresh_minutes = refresh_minutes
        self.fetcher = fetcher
        self.wake = threading.Event()
        self.last_build = 0
        os.makedirs(self.public, exist_ok=True)

    # ---------- the show list ----------

    def shows(self):
        """shows.json in the data folder (hand-kept), plus the shows the app subscribed to."""
        out = []
        try:
            with open(os.path.join(self.data, 'shows.json'), encoding='utf-8') as f:
                out += json.load(f).get('shows', [])
        except FileNotFoundError:
            pass
        rec = self.store.read('subscriptions')
        if rec:
            out += rec['data'].get('shows', [])
        return out

    def refresh(self):
        n = catalog.build(self.shows(), os.path.join(self.public, 'podcasts'), self.fetcher)
        self.last_build = int(time.time())
        return n

    def loop(self):
        while True:
            try:
                self.refresh()
            except Exception as e:     # noqa: BLE001 - try again next time
                print('refresh failed:', e, flush=True)
            self.wake.wait(self.refresh_minutes * 60)
            self.wake.clear()
            time.sleep(2)              # a burst of subscription writes is one refresh

    # ---------- HTTP ----------

    def handler(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            server_version = 'Brookstream/' + __version__

            def log_message(self, fmt, *args):
                if os.environ.get('BROOKSTREAM_LOG_REQUESTS'):
                    super().log_message(fmt, *args)

            def send_json(self, code, obj):
                body = json.dumps(obj, ensure_ascii=False).encode()
                self.send_response(code)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                if self.command != 'HEAD':
                    self.wfile.write(body)

            def authorized(self):
                if not server.token:
                    return True
                got = self.headers.get('Authorization', '')
                return hmac.compare_digest(got.encode(), ('Bearer ' + server.token).encode())

            def do_OPTIONS(self):
                self.send_response(204)
                self.send_header('Access-Control-Allow-Origin', '*')
                self.send_header('Access-Control-Allow-Methods', 'GET, PUT, POST, OPTIONS')
                self.send_header('Access-Control-Allow-Headers', 'Authorization, Content-Type, Range')
                self.end_headers()

            def route(self):
                path = urllib.parse.urlsplit(self.path).path
                if path == '/api/ping':
                    return self.send_json(200, {'name': 'brookstream', 'version': __version__,
                                                'features': ['records', 'podcasts', 'subscriptions'],
                                                'updated': server.last_build})
                if path.startswith('/files/'):
                    return self.file(urllib.parse.unquote(path[len('/files/'):]))
                if not path.startswith('/api/'):
                    return self.send_json(404, {'error': 'not found'})
                if not self.authorized():
                    return self.send_json(401, {'error': 'missing or wrong token'})
                if path.startswith('/api/records/'):
                    return self.record(path[len('/api/records/'):])
                if path == '/api/refresh' and self.command == 'POST':
                    server.wake.set()
                    return self.send_json(202, {'ok': True})
                return self.send_json(404, {'error': 'not found'})

            def record(self, key):
                try:
                    if self.command == 'GET':
                        rec = server.store.read(key)
                        return self.send_json(200, rec) if rec else self.send_json(404, {'error': 'no record'})
                    if self.command == 'PUT':
                        n = int(self.headers.get('Content-Length') or 0)
                        if n > MAX_BODY:
                            return self.send_json(413, {'error': 'too large'})
                        body = json.loads(self.rfile.read(n) or b'{}')
                        rec = server.store.write(key, body.get('data'), body.get('summary', ''))
                        if key == 'subscriptions':
                            server.wake.set()
                        return self.send_json(200, {'at': rec['at']})
                except KeyError:
                    return self.send_json(400, {'error': 'bad key'})
                except ValueError as e:
                    return self.send_json(400, {'error': str(e)})
                return self.send_json(405, {'error': 'method not allowed'})

            def file(self, rel):
                rel = posixpath.normpath('/' + rel).lstrip('/')
                full = os.path.join(server.public, rel)
                if not rel or not os.path.realpath(full).startswith(os.path.realpath(server.public) + os.sep) or not os.path.isfile(full):
                    return self.send_json(404, {'error': 'not found'})
                size = os.path.getsize(full)
                start, end = 0, size - 1
                rng = self.headers.get('Range', '')
                partial = rng.startswith('bytes=') and ',' not in rng
                if partial:
                    a, _, b = rng[6:].partition('-')
                    try:
                        if a:
                            start, end = int(a), (int(b) if b else size - 1)
                        else:
                            start = max(0, size - int(b))
                    except ValueError:
                        partial = False
                    if partial and (start > end or start >= size):
                        self.send_response(416)
                        self.send_header('Content-Range', 'bytes */%d' % size)
                        self.end_headers()
                        return
                    end = min(end, size - 1)
                self.send_response(206 if partial else 200)
                kind = mimetypes.guess_type(full)[0] or 'application/octet-stream'
                if kind == 'application/json':
                    kind += '; charset=utf-8'
                self.send_header('Content-Type', kind)
                self.send_header('Accept-Ranges', 'bytes')
                self.send_header('Content-Length', str(end - start + 1))
                self.send_header('Access-Control-Allow-Origin', '*')
                if partial:
                    self.send_header('Content-Range', 'bytes %d-%d/%d' % (start, end, size))
                self.send_header('Cache-Control', 'no-cache')
                self.end_headers()
                if self.command == 'HEAD':
                    return
                with open(full, 'rb') as f:
                    f.seek(start)
                    left = end - start + 1
                    while left > 0:
                        chunk = f.read(min(65536, left))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)

            do_GET = do_PUT = do_POST = do_HEAD = route

        return Handler

    def serve(self, host='0.0.0.0', port=8790):
        httpd = ThreadingHTTPServer((host, port), self.handler())
        print('Brookstream server %s on http://%s:%d (data: %s)' % (__version__, host, port, self.data), flush=True)
        return httpd
