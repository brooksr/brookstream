"""IMDb ratings and awards for the Watch list, from free public data. Each source is optional and fails soft.

- IMDb's ratings dataset (title.ratings.tsv.gz, refreshed daily; for personal, non-commercial use:
  https://developer.imdb.com/non-commercial-datasets/): rating and vote count by IMDb id. Turn it off with
  BROOKSTREAM_WATCH_IMDB=off.
- Every Academy Award nomination since 1929 (github.com/DLu/oscar_data): one download.
- Wikidata: Golden Globes, BAFTAs, Emmys and the Cannes, Venice and Berlin top prizes. Its query service
  is often slow or refusing, so it gets a time budget per run; awards it doesn't answer keep last week's
  copy and are tried again next time. BROOKSTREAM_WATCH_AWARDS=off turns awards off.

Awards come out as {IMDb id: ["Oscar: Best Picture", "BAFTA nominee: Best Film", ...]}, wins first.
"""
import csv
import gzip
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from . import catalog

IMDB_RATINGS = 'https://datasets.imdbws.com/title.ratings.tsv.gz'
OSCARS_CSV = 'https://raw.githubusercontent.com/DLu/oscar_data/main/oscars.csv'
WIKIDATA_API = 'https://www.wikidata.org/w/api.php'
WIKIDATA_SPARQL = 'https://query.wikidata.org/sparql'
AWARDS_DAYS = 7
WIKIDATA_BUDGET = 20 * 60      # seconds of Wikidata queries per run
WIKIDATA_GIVE_UP = 3           # refusals in a row before the rest wait for the next run
# Award families by the start of the award's English name ("Golden Globe Award for Best Actor" ->
# "Golden Globe: Best Actor"). Wikidata's award types are inconsistent, so names are what's matched.
AWARD_FAMILIES = [
    ('Golden Globe', ['Golden Globe Award for ']),
    ('BAFTA', ['BAFTA Award for ', 'British Academy Film Award for ', 'British Academy Television Award for ']),
    ('Emmy', ['Primetime Emmy Award for ']),
]
AWARD_SINGLES = {"Palme d'Or": "Cannes: Palme d'Or", 'Golden Lion': 'Venice: Golden Lion', 'Golden Bear': 'Berlin: Golden Bear'}
OSCAR_NAMES = {
    'BEST PICTURE': 'Best Picture', 'DIRECTING': 'Best Director',
    'ACTOR IN A LEADING ROLE': 'Best Actor', 'ACTRESS IN A LEADING ROLE': 'Best Actress',
    'ACTOR IN A SUPPORTING ROLE': 'Best Supporting Actor', 'ACTRESS IN A SUPPORTING ROLE': 'Best Supporting Actress',
    'WRITING (Original Screenplay)': 'Best Original Screenplay', 'WRITING (Adapted Screenplay)': 'Best Adapted Screenplay',
    'ANIMATED FEATURE FILM': 'Best Animated Feature', 'INTERNATIONAL FEATURE FILM': 'Best International Feature',
    'DOCUMENTARY (Feature)': 'Best Documentary', 'MUSIC (Original Score)': 'Best Original Score',
    'MUSIC (Original Song)': 'Best Original Song', 'VISUAL EFFECTS': 'Best Visual Effects',
}


def log(*a):
    print('[watch]', *a, flush=True)


def _download(url, path, max_age, timeout=120, opener=None):
    """path, refreshed when older than max_age seconds; the old copy stays if the download fails."""
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < max_age:
        return path
    try:
        data = opener(url) if opener else urllib.request.urlopen(
            urllib.request.Request(url, headers={'User-Agent': catalog.UA}), timeout=timeout).read()
        with open(path + '.part', 'wb') as f:
            f.write(data)
        os.replace(path + '.part', path)
    except Exception as e:     # noqa: BLE001
        log('download failed (%s): %s' % (url.split('/')[2], e) + ('; using the last copy' if os.path.exists(path) else ''))
        if not os.path.exists(path):
            return None
    return path


def imdb_ratings(cache, opener=None):
    """{IMDb id: (rating, votes)}."""
    f = _download(IMDB_RATINGS, os.path.join(cache, 'title.ratings.tsv.gz'), 86400, opener=opener)
    out = {}
    if not f:
        return out
    with gzip.open(f, 'rt', encoding='utf-8') as rows:
        next(rows, None)
        for row in rows:
            parts = row.rstrip('\n').split('\t')
            if len(parts) == 3:
                try:
                    out[parts[0]] = (float(parts[1]), int(parts[2]))
                except ValueError:
                    continue
    return out


def oscars(cache, opener=None):
    """{IMDb id: (wins, nominations)} as sets of "Best Picture"-style names."""
    f = _download(OSCARS_CSV, os.path.join(cache, 'oscars.csv'), AWARDS_DAYS * 86400, opener=opener)
    out = {}
    if not f:
        return out
    with open(f, encoding='utf-8') as rows:
        for x in csv.DictReader(rows, delimiter='\t'):
            if x.get('Class') in ('SciTech', 'Special') or not x.get('FilmId'):
                continue
            cat = x.get('CanonicalCategory', '')
            name = OSCAR_NAMES.get(cat) or 'Best ' + cat[:1] + cat[1:].lower()
            for imdb in x['FilmId'].split('|'):
                w, n = out.setdefault(imdb, (set(), set()))
                (w if x.get('Winner') == 'True' else n).add(name)
    return out


def _wikidata(url, params, tries=8):
    """GET with Wikidata's rate limits in mind: a pause per call, and Retry-After on 429 (it can be a minute)."""
    req = urllib.request.Request(url + '?' + urllib.parse.urlencode(params),
                                 headers={'User-Agent': catalog.UA, 'Accept': 'application/json'})
    for _ in range(tries):
        time.sleep(1)
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.loads(r.read().decode('utf-8'), strict=False)    # labels can hold raw control characters
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                raise
            time.sleep(int(e.headers.get('Retry-After') or 0) or 61)
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(30)
    raise RuntimeError('Wikidata kept refusing')


def award_items():
    """{award QID: "Golden Globe: Best Actor"} for every award in AWARD_FAMILIES and AWARD_SINGLES."""
    out = {}
    for family, prefixes in AWARD_FAMILIES:
        for prefix in prefixes:
            cont = 0
            while cont is not None:
                r = _wikidata(WIKIDATA_API, {'action': 'wbsearchentities', 'search': prefix.strip(), 'language': 'en',
                                             'type': 'item', 'limit': 50, 'continue': cont, 'format': 'json'})
                for x in r.get('search', []):
                    label = x.get('label', '')
                    if label.startswith(prefix):
                        out[x['id']] = family + ': ' + label[len(prefix):].strip()
                cont = r.get('search-continue')
    for name, short_name in AWARD_SINGLES.items():
        r = _wikidata(WIKIDATA_API, {'action': 'wbsearchentities', 'search': name, 'language': 'en', 'type': 'item',
                                     'limit': 5, 'format': 'json'})
        hit = next((x for x in r.get('search', []) if x.get('label') == name), None)
        if hit:
            out[hit['id']] = short_name
    return out


def award_rows(award):
    """[(IMDb id, "w" or "n")] for what won or was nominated for [award] (a QID), or None when Wikidata won't
    answer whole. One award per query: big ones time out or come back cut off."""
    q = '''SELECT ?imdb ?kind WHERE {
      { ?f wdt:P166 wd:%s. BIND("w" AS ?kind) } UNION { ?f wdt:P1411 wd:%s. BIND("n" AS ?kind) }
      ?f wdt:P345 ?imdb. FILTER(STRSTARTS(?imdb, "tt"))
    }''' % (award, award)
    req = urllib.request.Request(WIKIDATA_SPARQL + '?' + urllib.parse.urlencode({'query': q}),
                                 headers={'User-Agent': catalog.UA, 'Accept': 'text/tab-separated-values'})
    for _ in range(2):
        time.sleep(1)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                text = r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                return None
            time.sleep(min(int(e.headers.get('Retry-After') or 0) or 61, 120))
            continue
        except Exception:     # noqa: BLE001 - timeouts, dropped connections, resets
            time.sleep(20)
            continue
        lines = text.split('\n')
        rows = [re.match(r'^"(tt\d+)"\t"([wn])"$', line) for line in lines[1:] if line]
        if lines[0].startswith('?imdb') and text.endswith('\n') and all(rows):
            return [m.groups() for m in rows]
    return None


def combine(won, nom):
    out = {}
    for imdb in set(won) | set(nom):
        w = sorted(won.get(imdb, ()))
        n = sorted(a.replace(': ', ' nominee: ', 1) for a in nom.get(imdb, ()) if a not in won.get(imdb, ()))
        out[imdb] = w + n
    return out


def awards(cache, wikidata=True, opener=None):
    """{IMDb id: [award, ...]}, wins first. Cached a week; when Wikidata won't answer, last week's copy is
    used (awards rarely change), or the Oscars alone on a first run."""
    f = os.path.join(cache, 'awards.json')
    if os.path.exists(f) and time.time() - os.path.getmtime(f) < AWARDS_DAYS * 86400:
        with open(f, encoding='utf-8') as fh:
            return json.load(fh)
    won, nom = {}, {}
    for imdb, (w, n) in oscars(cache, opener).items():
        won.setdefault(imdb, set()).update('Oscar: ' + a for a in w)
        nom.setdefault(imdb, set()).update('Oscar: ' + a for a in n)
    if wikidata:
        try:
            items = award_items()
            per = os.path.join(cache, 'awards')
            os.makedirs(per, exist_ok=True)
            skipped, refused, stop = 0, 0, time.time() + WIKIDATA_BUDGET
            for award in sorted(items):
                af = os.path.join(per, award + '.json')
                if os.path.exists(af) and time.time() - os.path.getmtime(af) < AWARDS_DAYS * 86400:
                    with open(af, encoding='utf-8') as fh:
                        rows = json.load(fh)
                else:
                    rows = award_rows(award) if time.time() < stop and refused < WIKIDATA_GIVE_UP else None
                    refused = refused + 1 if rows is None else 0
                    if rows is None:
                        skipped += 1
                        rows = json.load(open(af, encoding='utf-8')) if os.path.exists(af) else []
                    else:
                        with open(af, 'w', encoding='utf-8') as fh:
                            json.dump(rows, fh)
                for imdb, kind in rows:
                    (won if kind == 'w' else nom).setdefault(imdb, set()).add(items[award])
            log('Wikidata: %d awards%s' % (len(items), ', %d not answered (older copies used)' % skipped if skipped else ''))
        except Exception as e:     # noqa: BLE001
            log('Wikidata awards failed (%s)' % e + ('; using the last copy' if os.path.exists(f) else '; Oscars only'))
            if os.path.exists(f):
                with open(f, encoding='utf-8') as fh:
                    return json.load(fh)
            return combine(won, nom)
    out = combine(won, nom)
    catalog.write_json(f, out)
    return out
