"""Small shared records (progress, skips, subscriptions…), one JSON file each, newest write wins."""
import json
import os
import re
import threading
import time

KEY = re.compile(r'[a-z0-9][a-z0-9-]{0,39}')


class Store:
    def __init__(self, folder):
        self.folder = folder
        os.makedirs(folder, exist_ok=True)
        self.lock = threading.Lock()

    def _path(self, key):
        if not KEY.fullmatch(key):
            raise KeyError(key)
        return os.path.join(self.folder, key + '.json')

    def read(self, key):
        """{'data': {...}, 'summary': str, 'at': unix} or None."""
        try:
            with open(self._path(key), encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            return None

    def write(self, key, data, summary=''):
        if not isinstance(data, dict):
            raise ValueError('data must be a JSON object')
        path = self._path(key)
        rec = {'data': data, 'summary': str(summary)[:255], 'at': int(time.time())}
        with self.lock:
            tmp = path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(rec, f, ensure_ascii=False, separators=(',', ':'))
            os.replace(tmp, path)
        return rec
