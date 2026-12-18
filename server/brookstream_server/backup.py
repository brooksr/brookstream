"""Backups of the server's state: records (progress, subscriptions…), your hand-kept shows.json, the ad-free
index, chapters and transcripts. Not the audio, artwork or caches: those are made again.

A copy is written to data/backups/ every night (the newest BROOKSTREAM_BACKUP_KEEP, default 7, are kept),
GET /api/backup downloads one, and `python -m brookstream_server restore FILE` puts one back.
"""
import io
import os
import tarfile
import time

KEEP_DEFAULT = 7


def wanted(data):
    """Paths (relative to the data folder) that make up the state."""
    out = []
    for rel in ('shows.json', 'adfree-state.json'):
        if os.path.isfile(os.path.join(data, rel)):
            out.append(rel)
    for folder, test in (('records', lambda n: n.endswith('.json')),
                         (os.path.join('public', 'podcasts', 'adfree'), lambda n: n.endswith('.json'))):
        full = os.path.join(data, folder)
        if os.path.isdir(full):
            out += [os.path.join(folder, n) for n in sorted(os.listdir(full)) if test(n)]
    return out


def make(data):
    """The state as .tar.gz bytes."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:gz') as tar:
        for rel in wanted(data):
            tar.add(os.path.join(data, rel), arcname=rel)
    return buf.getvalue()


def nightly(data, keep=KEEP_DEFAULT):
    folder = os.path.join(data, 'backups')
    os.makedirs(folder, exist_ok=True)
    name = time.strftime('brookstream-%Y%m%d.tar.gz')
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        with open(path + '.part', 'wb') as f:
            f.write(make(data))
        os.replace(path + '.part', path)
    old = sorted(n for n in os.listdir(folder) if n.startswith('brookstream-') and n.endswith('.tar.gz'))
    for n in old[:-keep] if keep > 0 else []:
        os.remove(os.path.join(folder, n))
    return path


def restore(data, archive):
    """Puts a backup back. Only the kinds of files a backup holds are taken; nothing outside the data folder."""
    allowed = ('shows.json', 'adfree-state.json', 'records/', 'public/podcasts/adfree/')
    n = 0
    with tarfile.open(archive, 'r:gz') as tar:
        for m in tar.getmembers():
            name = os.path.normpath(m.name)
            if not m.isfile() or name.startswith(('..', '/')) or not name.endswith('.json') or not name.startswith(allowed):
                continue
            dest = os.path.join(data, name)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with tar.extractfile(m) as src, open(dest + '.part', 'wb') as out:
                out.write(src.read())
            os.replace(dest + '.part', dest)
            n += 1
    return n
