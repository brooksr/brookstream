"""The HTTP server.

  GET  /api/ping                 {"name": "brookstream", "version", "features": [...]} (no token needed)
  GET  /api/records/<key>        {"data": {...}, "summary", "at"}, or 404 when there's none yet
  PUT  /api/records/<key>        body {"data": {...}, "summary": "..."}
  POST /api/refresh              re-read the feeds (and rescan the media folders) now
  GET  /api/backup               the server's state as .tar.gz (see backup.py)
  GET  /api/fetch?url=           a public feed or directory page, for the browser player (publishers that send no
                                 CORS header); never an address on this network
  GET  /files/<path>             what the server publishes (podcasts/…, watch/…), with byte ranges
  GET  /media/…                  your own books, music and video (media.py), when folders are set
  GET  /                         the browser player

With a token set, /api/ (except ping) needs "Authorization: Bearer <token>". Files are public to whoever can
reach the server: keep it on your home network or behind a VPN.
"""
import hmac
import ipaddress
import json
import mimetypes
import os
import posixpath
import re
import socket
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__, adfree, backup, catalog, media, watch
from . import addons as addons_mod
from .store import Store

MAX_BODY = 8 * 1024 * 1024
FETCH_MAX = catalog.MAX_FEED


def public_url(url):
    """Raises ValueError unless [url] is http(s) and every address its host has is a public one."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname:
        raise ValueError('only http and https addresses')
    try:
        infos = socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == 'https' else 80))
    except socket.gaierror:
        raise ValueError('unknown host') from None
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split('%')[0])
        if not ip.is_global:
            raise ValueError('not a public address')


class _PublicRedirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only to another public address."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


PUBLIC_OPENER = urllib.request.build_opener(_PublicRedirects)


class Server:
    # The browser player: its page, scripts, and the app's starter lists (audiobooks, news feeds), at the same paths
    # as in the repository so the page works unchanged from a server, GitHub Pages or a plain folder.
    WEB_FILES = ('index.html', 'app.js', 'feeds.js', 'ranges.js', 'detector.js', 'demo.js',
                 'android/core/src/main/assets/audiobooks.json', 'android/core/src/main/assets/news.json')

    def __init__(self, data, token='', refresh_minutes=30, fetcher=catalog.fetch, env=None, web=None, addons=None):
        env = os.environ if env is None else env
        self.data = os.path.abspath(data)
        self.addons = addons or addons_mod.load(env.get('BROOKSTREAM_ADDONS', ''), self.data)
        self.public = os.path.join(self.data, 'public')
        self.store = Store(os.path.join(self.data, 'records'))
        self.token = token
        self.refresh_minutes = refresh_minutes
        self.fetcher = fetcher
        self.wake = threading.Event()
        self.last_build = 0
        os.makedirs(self.public, exist_ok=True)
        self.adfree = adfree.AdFree(self, adfree.Config(env), fetcher, self.addons)
        self.watch = watch.Catalogue(self.data, env)
        self.media = media.Library(self.data, env, self.watch.tmdb)
        self.backup_keep = int(env.get('BROOKSTREAM_BACKUP_KEEP', backup.KEEP_DEFAULT))
        here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.web = web or env.get('BROOKSTREAM_WEB') or (here if os.path.isfile(os.path.join(here, 'index.html')) else '')

    def features(self):
        out = ['records', 'podcasts', 'subscriptions', 'backup', 'fetch']
        if self.adfree.cfg.enabled:
            out.append('adfree')
        if self.watch.enabled:
            out.append('watch')
        if self.media.enabled:
            out.append('media')
        if self.web:
            out.append('web')
        return out

    # ---------- the show list ----------

    def shows(self):
        """shows.json in the data folder (hand-kept), plus the shows the app subscribed to."""
        out = []
        try:
            with open(os.path.join(self.data, 'shows.json'), encoding='utf-8') as f:
                out += json.load(f).get('shows', [])
        except FileNotFoundError:
            pass
        # The phone's list (it writes all of it each time) and the browser player's, each in its own record.
        for key in ('subscriptions', 'subscriptions-browser'):
            rec = self.store.read(key)
            if rec:
                out += rec['data'].get('shows', [])
        seen, shows = set(), []
        for show in out:
            feed = (show.get('feed') or '').strip()
            if feed and feed not in seen:
                seen.add(feed)
                shows.append(show)
        return shows

    def refresh(self):
        n = catalog.build(self.shows(), os.path.join(self.public, 'podcasts'), self.fetcher, addons=self.addons)
        self.last_build = int(time.time())
        return n

    def start(self):
        """The background work: feeds, the ad-free pass, the Watch list, media scans, backups."""
        threading.Thread(target=self.loop, daemon=True, name='feeds').start()
        threading.Thread(target=self.adfree.loop, daemon=True, name='adfree').start()
        threading.Thread(target=self.slow_loop, daemon=True, name='slow').start()

    def slow_loop(self):
        """Hourly: back up once a day, rebuild the Watch list weekly."""
        while True:
            try:
                backup.nightly(self.data, self.backup_keep)
            except Exception as e:     # noqa: BLE001
                print('backup failed:', e, flush=True)
            if self.watch.enabled and self.watch.due():
                try:
                    print('watch list: %d titles' % self.watch.build(), flush=True)
                except Exception as e:     # noqa: BLE001
                    print('watch list failed:', e, flush=True)
            time.sleep(3600)

    def loop(self):
        while True:
            try:
                self.refresh()
            except Exception as e:     # noqa: BLE001 - try again next time
                print('refresh failed:', e, flush=True)
            if self.media.enabled:
                try:
                    print('media:', self.media.scan(), flush=True)
                except Exception as e:     # noqa: BLE001
                    print('media scan failed:', e, flush=True)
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

            def base(self):
                host = self.headers.get('X-Forwarded-Host') or self.headers.get('Host') or '127.0.0.1'
                proto = self.headers.get('X-Forwarded-Proto') or 'http'
                return '%s://%s' % (proto, host)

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
                                                'features': server.features(), 'updated': server.last_build})
                if path.startswith('/files/'):
                    rel = posixpath.normpath('/' + urllib.parse.unquote(path[len('/files/'):])).lstrip('/')
                    return self.file(os.path.join(server.public, rel), server.public)
                if path.startswith('/media/'):
                    return self.media(path[len('/media/'):], urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query))
                if path == '/' or path.lstrip('/') in Server.WEB_FILES:
                    if not server.web:
                        return self.send_json(404, {'error': 'no browser player here'})
                    return self.file(os.path.join(server.web, path.lstrip('/') or 'index.html'), server.web, cache='no-cache')
                if not path.startswith('/api/'):
                    return self.send_json(404, {'error': 'not found'})
                if not self.authorized():
                    return self.send_json(401, {'error': 'missing or wrong token'})
                if path.startswith('/api/records/'):
                    return self.record(path[len('/api/records/'):])
                if path == '/api/fetch' and self.command in ('GET', 'HEAD'):
                    return self.fetch_for_browser(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('url', [''])[0])
                if path == '/api/refresh' and self.command == 'POST':
                    server.wake.set()
                    return self.send_json(202, {'ok': True})
                if path == '/api/backup' and self.command in ('GET', 'HEAD'):
                    body = backup.make(server.data)
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/gzip')
                    self.send_header('Content-Disposition', 'attachment; filename="%s"' % time.strftime('brookstream-%Y%m%d.tar.gz'))
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    if self.command != 'HEAD':
                        self.wfile.write(body)
                    return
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
                        if key in ('subscriptions', 'subscriptions-browser'):
                            server.wake.set()
                        return self.send_json(200, {'at': rec['at']})
                except KeyError:
                    return self.send_json(400, {'error': 'bad key'})
                except ValueError as e:
                    return self.send_json(400, {'error': str(e)})
                return self.send_json(405, {'error': 'method not allowed'})

            def media(self, rest, query):
                lib = server.media
                base = self.base() + '/media'
                q = query.get('q', [''])[0]
                if rest == 'watch/search':
                    if not server.watch.enabled:
                        return self.send_json(404, {'error': 'Set BROOKSTREAM_TMDB_KEY on the server to search TMDB.'})
                    if len(q.strip()) < 2:
                        return self.send_json(200, {'titles': []})
                    return self.send_json(200, {'titles': server.watch.search(q.strip())})
                if not lib.enabled:
                    return self.send_json(404, {'error': 'No media folders are set on the server.'})
                if rest.startswith('file/') or rest.startswith('art/'):
                    full = lib.file(rest[5:]) if rest.startswith('file/') else lib.art(rest[4:])
                    if not full:
                        return self.send_json(404, {'error': 'not found'})
                    return self.file(full, None, cache='max-age=86400')
                answers = {
                    'books.json': lambda: lib.books_json(base),
                    'music/albums': lambda: lib.albums_json(base, q),
                    'music/shuffle': lambda: lib.shuffle_json(base, int((query.get('n') or ['100'])[0] or 100)),
                    'video/library': lambda: lib.video_json(base),
                }
                if rest in answers:
                    return self.send_json(200, answers[rest]())
                for prefix, fn in (('music/album/', lib.album_json), ('video/library/', lib.episodes_json)):
                    if rest.startswith(prefix):
                        got = fn(base, rest[len(prefix):])
                        return self.send_json(200, got) if got is not None else self.send_json(404, {'error': 'not found'})
                return self.send_json(404, {'error': 'not found'})

            def fetch_for_browser(self, url):
                """A feed or directory page the browser player can't read itself (no CORS), fetched here: public
                http(s) addresses only (not this network's), text, JSON or XML, as large as a feed the catalogue reads."""
                try:
                    public_url(url)
                    req = urllib.request.Request(url, headers={'User-Agent': catalog.UA, 'Accept': '*/*'})
                    with PUBLIC_OPENER.open(req, timeout=20) as r:
                        kind = r.headers.get('Content-Type', 'application/octet-stream')
                        if not re.search(r'xml|json|text|rss|atom', kind, re.I):
                            return self.send_json(415, {'error': 'not a feed: ' + kind})
                        body = r.read(FETCH_MAX + 1)
                except ValueError as e:
                    return self.send_json(400, {'error': str(e)})
                except Exception as e:     # noqa: BLE001 - the remote side's failure, reported to the browser
                    return self.send_json(502, {'error': str(e)[:200]})
                if len(body) > FETCH_MAX:
                    return self.send_json(413, {'error': 'too large'})
                self.send_response(200)
                self.send_header('Content-Type', kind)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Access-Control-Allow-Origin', '*')
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                if self.command != 'HEAD':
                    self.wfile.write(body)

            def file(self, full, root, cache='no-cache'):
                """Sends a file, with byte ranges. [root]: it must be inside this folder (None: already checked)."""
                inside = root is None or os.path.realpath(full).startswith(os.path.realpath(root) + os.sep)
                if not inside or not os.path.isfile(full):
                    return self.send_json(404, {'error': 'not found'})
                kind = mimetypes.guess_type(full)[0] or 'application/octet-stream'
                # A big list with a gzipped copy beside it (watch.json.gz) goes compressed to clients that take it.
                gz = full + '.gz'
                packed = ('gzip' in self.headers.get('Accept-Encoding', '') and not self.headers.get('Range')
                          and os.path.isfile(gz) and os.path.getmtime(gz) >= os.path.getmtime(full))
                if packed:
                    full = gz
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
                if packed:
                    self.send_header('Content-Encoding', 'gzip')
                    self.send_header('Vary', 'Accept-Encoding')
                if kind == 'application/json':
                    kind += '; charset=utf-8'
                self.send_header('Content-Type', kind)
                self.send_header('Accept-Ranges', 'bytes')
                self.send_header('Content-Length', str(end - start + 1))
                self.send_header('Access-Control-Allow-Origin', '*')
                if partial:
                    self.send_header('Content-Range', 'bytes %d-%d/%d' % (start, end, size))
                self.send_header('Cache-Control', cache)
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
