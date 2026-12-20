"""The Watch list: what's on the streaming services you pay for, from TMDB, with your own API key.

    BROOKSTREAM_TMDB_KEY        a TMDB API key (v3 key or v4 read token): https://www.themoviedb.org/settings/api
    BROOKSTREAM_WATCH_REGION    where you watch, as a country code (default US)
    BROOKSTREAM_WATCH_SERVICES  which of SERVICES you have, comma-separated (default: all of them)
    BROOKSTREAM_WATCH_PAGES     pages of 20 titles per service and kind, most popular first (default 25; 500 lists
                                everything with MIN_VOTES votes, which takes far longer the first time)
    BROOKSTREAM_WATCH_IMDB      off: no IMDb ratings (ratings.py)
    BROOKSTREAM_WATCH_AWARDS    off, oscars (only), or on (default: Oscars plus Wikidata's other awards)

Writes public/watch/watch.json weekly (the app's Watch tab reads it): for each service, its most popular titles
with enough votes, each with genres, rating, cast, trailer, IMDb id, IMDb rating, awards and which of your
services carry it, plus popular and well-rated titles none of them carry ("elsewhere": where else they stream).
Availability is JustWatch's data, through TMDB.

This product uses the TMDB API but is not endorsed or certified by TMDB.
"""
import concurrent.futures
import gzip
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import catalog, ratings

API = 'https://api.themoviedb.org/3'
ATTRIBUTION = 'This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.'

# Key, label, and a pattern for TMDB's provider names that count as it (ad tiers count; Amazon/Apple/Roku
# "Channel" add-ons don't). Matched by name, so TMDB's renumbering of providers doesn't matter.
SERVICES = [
    ('netflix', 'Netflix', r'^netflix\b'),
    ('prime', 'Prime Video', r'^amazon prime video\b'),
    ('disney', 'Disney+', r'^disney plus\b|^disney\+'),
    ('hulu', 'Hulu', r'^hulu$'),
    ('max', 'Max', r'^(hbo )?max\b'),
    ('paramount', 'Paramount+', r'^paramount(\+| plus)'),
    ('apple', 'Apple TV+', r'^apple tv(\+| plus)$'),
    ('peacock', 'Peacock', r'^peacock'),
    ('tubi', 'Tubi', r'^tubi\b'),
    ('pluto', 'Pluto TV', r'^pluto tv\b'),
    ('youtube', 'YouTube', r'^youtube( free| premium)?$'),
]
MIN_VOTES = 50
PAGES = 25           # per service and kind: 500 titles, most popular first
# Not on your services: the most popular (pages of 20) and the best rated (BEST_VOTES+ votes), kept when
# none of your services carry them.
ELSEWHERE_PAGES = {'movie': (25, 15), 'tv': (10, 5)}
ELSEWHERE_VOTES = 300
BEST_VOTES = 2000
MAX_PAGES = 500      # TMDB's limit for discover
OVERVIEW = 400
CAST = 5
CACHE_DAYS = 6
REBUILD_DAYS = 7


def short(text, limit):
    text = re.sub(r'\s+', ' ', text or '').strip()
    return text if len(text) <= limit else text[:limit].rsplit(' ', 1)[0] + '…'


class Tmdb:
    def __init__(self, key, cache, region='US', opener=None):
        self.key, self.cache, self.region = key.strip(), cache, region.upper()
        self.opener = opener or self._open
        os.makedirs(cache, exist_ok=True)

    def _open(self, url, headers):
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
            return json.load(r)

    def get(self, path, cache_days=CACHE_DAYS, **params):
        name = re.sub(r'[^a-z0-9]+', '_', (path + '_' + '_'.join('%s%s' % kv for kv in sorted(params.items()))).lower())[:180]
        f = os.path.join(self.cache, name + '.json')
        if cache_days and os.path.exists(f) and time.time() - os.path.getmtime(f) < cache_days * 86400:
            with open(f, encoding='utf-8') as fh:
                return json.load(fh)
        headers = {'User-Agent': catalog.UA, 'Accept': 'application/json'}
        if len(self.key) > 40:          # a v4 read access token
            headers['Authorization'] = 'Bearer ' + self.key
        else:
            params = dict(params, api_key=self.key)
        url = API + path + '?' + urllib.parse.urlencode(params)
        last = None
        for wait in (0, 2, 10):
            time.sleep(wait)
            try:
                data = self.opener(url, headers)
                break
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                if e.code != 429 and e.code < 500:
                    raise
                last = e
            except (urllib.error.URLError, TimeoutError) as e:
                last = e
        else:
            raise last
        if cache_days:
            tmp = '%s.%d.part' % (f, threading.get_ident())     # the same request can run on two threads
            with open(tmp, 'w', encoding='utf-8') as fh:
                json.dump(data, fh)
            os.replace(tmp, f)
        return data

    def prune(self):
        for n in os.listdir(self.cache):
            f = os.path.join(self.cache, n)
            if n.endswith('.part') or time.time() - os.path.getmtime(f) > CACHE_DAYS * 86400:
                os.remove(f)

    def lookup(self, kind, name, year=0):
        """A movie or show by name: {imdb, overview, poster (full URL), year}, or None. For the media library."""
        if not name:
            return None
        params = {'query': name}
        if year:
            params['year' if kind == 'movie' else 'first_air_date_year'] = year
        hits = (self.get('/search/' + kind, cache_days=30, **params) or {}).get('results', [])
        if not hits:
            return None
        d = self.get('/%s/%d' % (kind, hits[0]['id']), cache_days=30, append_to_response='external_ids') or {}
        date = d.get('release_date') or d.get('first_air_date') or ''
        return {'imdb': (d.get('external_ids') or {}).get('imdb_id') or '', 'overview': short(d.get('overview'), OVERVIEW),
                'poster': 'https://image.tmdb.org/t/p/w342' + d['poster_path'] if d.get('poster_path') else '',
                'year': int(date[:4]) if date[:4].isdigit() else 0}


class Catalogue:
    def __init__(self, data, env=os.environ, opener=None, data_opener=None):
        key = env.get('BROOKSTREAM_TMDB_KEY', '')
        self.pages = max(1, min(MAX_PAGES, int(env.get('BROOKSTREAM_WATCH_PAGES', PAGES))))
        self.imdb = env.get('BROOKSTREAM_WATCH_IMDB', 'on') != 'off'
        self.awards = env.get('BROOKSTREAM_WATCH_AWARDS', 'on')
        self.data_opener = data_opener            # url -> bytes, for the ratings and awards files (tests)
        self.ratings_cache = os.path.join(data, 'cache', 'ratings')
        self.region = env.get('BROOKSTREAM_WATCH_REGION', 'US').upper()
        chosen = [s.strip().lower() for s in env.get('BROOKSTREAM_WATCH_SERVICES', '').split(',') if s.strip()]
        self.services = [s for s in SERVICES if not chosen or s[0] in chosen]
        self.tmdb = Tmdb(key, os.path.join(data, 'cache', 'tmdb'), self.region, opener) if key else None
        self.out = os.path.join(data, 'public', 'watch', 'watch.json')
        self.providers = {}

    @property
    def enabled(self):
        return self.tmdb is not None

    def due(self):
        try:
            return time.time() - os.path.getmtime(self.out) > REBUILD_DAYS * 86400
        except OSError:
            return True

    def _providers(self):
        """TMDB provider id -> our service key, in this region."""
        out = {}
        for kind in ('movie', 'tv'):
            for p in (self.tmdb.get('/watch/providers/' + kind, watch_region=self.region) or {}).get('results', []):
                name = (p.get('provider_name') or '').lower()
                if 'channel' in name:
                    continue
                for key, _, pattern in self.services:
                    if re.search(pattern, name):
                        out[p['provider_id']] = key
        return out

    def _discover(self, kind, ids):
        params = dict(watch_region=self.region, with_watch_providers='|'.join(map(str, ids)),
                      with_watch_monetization_types='flatrate|free|ads', include_adult='false',
                      sort_by='popularity.desc', **{'vote_count.gte': MIN_VOTES})
        found = []
        first = self.tmdb.get('/discover/' + kind, page=1, **params) or {}
        pages = min(first.get('total_pages', 1), self.pages)
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            rest = list(pool.map(lambda p: self.tmdb.get('/discover/' + kind, page=p, **params) or {}, range(2, pages + 1)))
        for data in [first] + rest:
            found += [r['id'] for r in data.get('results', [])]
        return found

    def title(self, kind, tid):
        extra = 'external_ids,videos,credits,watch/providers,' + ('release_dates' if kind == 'movie' else 'content_ratings')
        d = self.tmdb.get('/%s/%d' % (kind, tid), append_to_response=extra)
        if not d:
            return None
        here = (d.get('watch/providers') or {}).get('results', {}).get(self.region, {})
        on = {self.providers[p['provider_id']] for k in ('flatrate', 'free', 'ads') for p in here.get(k, []) if p['provider_id'] in self.providers}
        services = [s for s, _, _ in self.services if s in on]
        crew = (d.get('credits') or {}).get('crew', [])
        if kind == 'movie':
            name, date = d.get('title', ''), d.get('release_date', '')
            by = [c['name'] for c in crew if c.get('job') == 'Director'][:2]
        else:
            name, date = d.get('name', ''), d.get('first_air_date', '')
            by = [c['name'] for c in d.get('created_by', [])][:2]
        videos = [v for v in (d.get('videos') or {}).get('results', []) if v.get('site') == 'YouTube' and v.get('type') in ('Trailer', 'Teaser')]
        videos.sort(key=lambda v: (v['type'] != 'Trailer', not v.get('official'), v.get('iso_639_1') != 'en'))
        out = {
            'id': ('m' if kind == 'movie' else 't') + str(tid), 'kind': kind, 'title': name,
            'year': int(date[:4]) if date[:4].isdigit() else 0,
            'genres': [g['name'] for g in d.get('genres', [])], 'rated': self._rating(d, kind),
            'overview': short(d.get('overview'), OVERVIEW), 'poster': d.get('poster_path') or '',
            'backdrop': d.get('backdrop_path') or '', 'imdb': (d.get('external_ids') or {}).get('imdb_id') or '',
            'tmdb': round(d.get('vote_average') or 0, 1), 'popularity': round(d.get('popularity') or 0, 1),
            'cast': [c['name'] for c in (d.get('credits') or {}).get('cast', [])[:CAST]], 'by': by,
            'trailer': videos[0]['key'] if videos else '', 'services': services,
        }
        if not services:
            others = []
            for k in ('flatrate', 'free', 'ads'):
                for p in here.get(k, []):
                    n = p.get('provider_name') or ''
                    if n and n not in others and 'Channel' not in n and 'with Ads' not in n:
                        others.append(n)
            out['elsewhere'] = others[:4] + (['Rent or buy'] if here.get('rent') or here.get('buy') else [])
        if kind == 'movie':
            out['runtime'] = d.get('runtime') or 0
        else:
            last = d.get('last_air_date') or ''
            out.update(seasons=d.get('number_of_seasons') or 0, ended=d.get('status') in ('Ended', 'Canceled'),
                       lastYear=int(last[:4]) if last[:4].isdigit() else 0)
        return out

    def _rating(self, d, kind):
        if kind == 'movie':
            for c in (d.get('release_dates') or {}).get('results', []):
                if c['iso_3166_1'] == self.region:
                    certs = [r['certification'] for r in c['release_dates'] if r.get('certification')]
                    return certs[0] if certs else ''
        else:
            for c in (d.get('content_ratings') or {}).get('results', []):
                if c['iso_3166_1'] == self.region:
                    return c.get('rating', '')
        return ''

    def build(self):
        self.tmdb.prune()
        self.providers = self._providers()
        titles = []
        for kind in ('movie', 'tv'):
            listed = []
            for key, _, _ in self.services:
                ids = [p for p, k in self.providers.items() if k == key]
                if ids:
                    listed += [i for i in self._discover(kind, ids) if i not in listed]
            popular, best = ELSEWHERE_PAGES[kind]
            base = dict(watch_region=self.region, include_adult='false', **{'vote_count.gte': ELSEWHERE_VOTES})
            jobs = [dict(base, sort_by='popularity.desc', page=p) for p in range(1, popular + 1)]
            jobs += [dict(base, sort_by='vote_average.desc', page=p, **{'vote_count.gte': BEST_VOTES}) for p in range(1, best + 1)]
            with concurrent.futures.ThreadPoolExecutor(6) as pool:
                for data in pool.map(lambda j: self.tmdb.get('/discover/' + kind, **j) or {}, jobs):
                    listed += [r['id'] for r in data.get('results', [])]
            listed = list(dict.fromkeys(listed))
            with concurrent.futures.ThreadPoolExecutor(6) as pool:
                titles += [t for t in pool.map(lambda i: self.title(kind, i), listed) if t]
        self._rate(titles)
        titles.sort(key=lambda x: -x['popularity'])
        data = {'updated': int(time.time()), 'images': 'https://image.tmdb.org/t/p/', 'region': self.region,
                'attribution': ATTRIBUTION,
                'services': [{'key': k, 'label': label} for k, label, _ in self.services], 'titles': titles}
        catalog.write_json(self.out, data)
        # A gzipped copy (about a third the size), served to clients that take it while it's the newer file.
        tmp = self.out + '.gz.part'
        with gzip.open(tmp, 'wt', encoding='utf-8', compresslevel=9) as f:
            json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
        os.replace(tmp, self.out + '.gz')
        return len(titles)

    def _rate(self, titles):
        """IMDb ratings and awards onto [titles], by IMDb id (ratings.py)."""
        os.makedirs(self.ratings_cache, exist_ok=True)
        scores = ratings.imdb_ratings(self.ratings_cache, self.data_opener) if self.imdb else {}
        prizes = ratings.awards(self.ratings_cache, self.awards == 'on', self.data_opener) if self.awards != 'off' else {}
        for t in titles:
            if t['imdb'] in scores:
                t['imdbRating'], t['imdbVotes'] = scores[t['imdb']]
            if prizes.get(t['imdb']):
                t['awards'] = prizes[t['imdb']]

    def search(self, q):
        """Titles matching [q], in watch.json's format (the app's Watch search, beyond the list)."""
        if not self.providers:
            self.providers = self._providers()
        hits = (self.tmdb.get('/search/multi', cache_days=1, query=q, include_adult='false') or {}).get('results', [])
        hits = [h for h in hits if h.get('media_type') in ('movie', 'tv')][:12]
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            return [t for t in pool.map(lambda h: self.title(h['media_type'], h['id']), hits) if t]
