"""Model answers that survive a restart: place/station names in English, service notices, dish checks, hotel keywords.

A Saved cache is a dict that loads <TRIPSTEP_CACHE_DIR>/<name>.json at start and writes it back (atomically, about a
second after the last change) when it changes. Without TRIPSTEP_CACHE_DIR (tests, a plain `uvicorn` run) it is an
ordinary in-memory dict. `run.py` sets the folder to .runtime/cache, so whatever was looked up in rehearsal is instant
on stage after a restart. Delete the folder to forget everything.
"""
import json
import logging
import os
import threading
from pathlib import Path

_log = logging.getLogger('tripstep.cache')


def folder():
    path = os.getenv('TRIPSTEP_CACHE_DIR')
    return Path(path) if path else None


class Saved(dict):
    def __init__(self, name, limit=5000, delay=1.0):
        super().__init__()
        self.limit, self.delay = limit, delay
        self._lock = threading.Lock()
        self._timer = None
        base = folder()
        self.path = base / f'{name}.json' if base else None
        if self.path and self.path.is_file():
            try:
                data = json.loads(self.path.read_text(encoding='utf-8'))
                if isinstance(data, dict):
                    super().update(data)
            except (OSError, ValueError):
                _log.warning('ignoring unreadable cache %s', self.path)

    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        self._changed()

    def update(self, *a, **k):
        super().update(*a, **k)
        self._changed()

    def clear(self):
        super().clear()
        self._changed()

    def _changed(self):
        while len(self) > self.limit:  # oldest first
            super().pop(next(iter(self)))
        if not self.path:
            return
        with self._lock:
            if self._timer is None:
                self._timer = threading.Timer(self.delay, self.save)
                self._timer.daemon = True
                self._timer.start()

    def save(self):
        with self._lock:
            self._timer = None
            if not self.path:
                return
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_suffix('.tmp')
                tmp.write_text(json.dumps(dict(self), ensure_ascii=False), encoding='utf-8')
                tmp.replace(self.path)
            except (OSError, TypeError, ValueError, RuntimeError) as error:
                _log.warning('could not save cache %s (%s)', self.path, type(error).__name__)
