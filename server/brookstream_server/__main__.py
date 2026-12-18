"""python -m brookstream_server [--data DIR] [--port 8790] [--refresh-minutes 30]
python -m brookstream_server --data DIR backup FILE      write a backup of the state to FILE
python -m brookstream_server --data DIR restore FILE     put a backup back (stop the server first)
python -m brookstream_server --data DIR adfree EPISODE   make one episode's ad-free copy now
python -m brookstream_server --data DIR watch            build the Watch list now

The token comes from BROOKSTREAM_TOKEN (recommended), so it stays out of the process list. The other settings
are environment variables too; see server/README.md.
"""
import argparse
import json
import os

from . import backup
from .app import Server


def main():
    p = argparse.ArgumentParser(prog='brookstream_server', description='Brookstream self-hosted server')
    p.add_argument('--data', default=os.environ.get('BROOKSTREAM_DATA', './data'))
    p.add_argument('--host', default=os.environ.get('BROOKSTREAM_HOST', '0.0.0.0'))
    p.add_argument('--port', type=int, default=int(os.environ.get('BROOKSTREAM_PORT', '8790')))
    p.add_argument('--refresh-minutes', type=int, default=int(os.environ.get('BROOKSTREAM_REFRESH_MINUTES', '30')))
    p.add_argument('command', nargs='?', choices=['serve', 'backup', 'restore', 'adfree', 'watch'], default='serve')
    p.add_argument('arg', nargs='?')
    a = p.parse_args()
    data = os.path.abspath(a.data)
    if a.command == 'backup':
        with open(a.arg or 'brookstream-backup.tar.gz', 'wb') as f:
            f.write(backup.make(data))
        return print('Wrote', a.arg or 'brookstream-backup.tar.gz')
    if a.command == 'restore':
        return print('Restored %d files.' % backup.restore(data, a.arg))
    if a.command == 'adfree':
        return print(json.dumps(Server(data).adfree.process(a.arg), indent=1))
    if a.command == 'watch':
        s = Server(data)
        if not s.watch.enabled:
            raise SystemExit('Set BROOKSTREAM_TMDB_KEY first.')
        return print('%d titles' % s.watch.build())
    token = os.environ.get('BROOKSTREAM_TOKEN', '')
    if not token:
        print('Warning: no BROOKSTREAM_TOKEN set: anyone who can reach this server can read and change its records.', flush=True)
    server = Server(a.data, token, a.refresh_minutes)
    print('Features:', ', '.join(server.features()), flush=True)
    server.start()
    server.serve(a.host, a.port).serve_forever()


if __name__ == '__main__':
    main()
