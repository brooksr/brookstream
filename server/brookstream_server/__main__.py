"""python -m brookstream_server [--data DIR] [--port 8790] [--refresh-minutes 30]

The token comes from BROOKSTREAM_TOKEN (recommended), so it stays out of the process list.
"""
import argparse
import os
import threading

from .app import Server


def main():
    p = argparse.ArgumentParser(prog='brookstream_server', description='Brookstream self-hosted server')
    p.add_argument('--data', default=os.environ.get('BROOKSTREAM_DATA', './data'))
    p.add_argument('--host', default=os.environ.get('BROOKSTREAM_HOST', '0.0.0.0'))
    p.add_argument('--port', type=int, default=int(os.environ.get('BROOKSTREAM_PORT', '8790')))
    p.add_argument('--refresh-minutes', type=int, default=int(os.environ.get('BROOKSTREAM_REFRESH_MINUTES', '30')))
    a = p.parse_args()
    token = os.environ.get('BROOKSTREAM_TOKEN', '')
    if not token:
        print('Warning: no BROOKSTREAM_TOKEN set: anyone who can reach this server can read and change its records.', flush=True)
    server = Server(a.data, token, a.refresh_minutes)
    threading.Thread(target=server.loop, daemon=True).start()
    server.serve(a.host, a.port).serve_forever()


if __name__ == '__main__':
    main()
