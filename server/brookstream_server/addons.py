"""What a setup adds to the server without changing it: the server-side counterpart of the app's Addons.

Every default does nothing, so the server behaves as documented. A private setup subclasses Addons and
either passes an instance to Server(..., addons=...) / AdFree(..., addons=...), or names it in
BROOKSTREAM_ADDONS=module:Class (the module must be importable, for example from PYTHONPATH).

Typical uses: reaching a model or a speech-to-text machine some other way (one you wake first, a fallback
chain), records the apps keep somewhere else, and learning from what was found.
"""
import importlib
import os
import sys


class Later(Exception):
    """Raised by an add-on when nothing can do this now (the model's machine is asleep or busy): the episode
    waits and is tried again, without counting as a failed try."""


class Addons:
    def transcribe(self, ep, path, total, urgent):
        """[(start, end, text)] for episode ep's audio at path, or None to use the configured speech-to-text.
        urgent: someone is waiting for this episode (it's playing). May raise Later."""
        return None

    def ask(self, ep, urgent):
        """A function ask(system, user) -> the model's reply text, or None to use the configured model.
        It may raise Later."""
        return None

    def record(self, key):
        """A record the apps write (progress, adfree-requests, skips) kept somewhere other than this server,
        as {'data': {...}}; None to read the server's own. Like the app's HomeServer.read."""
        return None

    def episodes(self, show, eps, out):
        """A show's episodes as read from its feed (newest first), before they're written to shows/<id>.json
        under out: add fields, or write files of your own beside them. Returns the episodes."""
        return eps

    def found(self, ep, entry, extras, read):
        """After an episode is done: its index entry, extras and read_episode's answer (None with no model)."""


def load(spec=None, data=None):
    """The Addons named by BROOKSTREAM_ADDONS (module:Class), or the defaults. The module may be in the data
    folder's addons/ (data/addons/myhouse.py for myhouse:MyHouse), or anywhere on the Python path."""
    spec = spec if spec is not None else os.environ.get('BROOKSTREAM_ADDONS', '')
    if not spec:
        return Addons()
    folder = os.path.join(data, 'addons') if data else ''
    if folder and os.path.isdir(folder) and folder not in sys.path:
        sys.path.insert(0, folder)
    module, _, name = spec.partition(':')
    return getattr(importlib.import_module(module), name or 'Addons')()
