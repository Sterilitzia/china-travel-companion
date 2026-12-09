"""Shared Amap Web Service call: the free key allows about 3 requests a second, so a "too many requests" answer
is retried after a short wait instead of failing the place search, route or location lookup."""
import copy
import json
import threading
import time

from .cache import Saved, folder
from .timing import span

BUSY = 'CUQPS_HAS_EXCEEDED_THE_LIMIT'
# Place lookups barely change, so a successful answer is reused for a day (routes are not cached: they depend on the time).
# On when the app runs with a cache folder (run.py, scripts/bench.py); tests always reach their fake Amap.
CACHED = ('place/text', 'place/around', 'geocode/regeo')
TTL_S = 24 * 3600
_CACHE = Saved('amap', limit=1000)  # "url params" without the key → [unix time, data]; kept across restarts
_CACHE_LOCK = threading.Lock()


def get_json(client, url, params, waits=(0.4, 0.8)):
    cacheable = url.endswith(CACHED) and folder() is not None
    if cacheable:
        key = url + ' ' + json.dumps(sorted((k, str(v)) for k, v in params.items() if k != 'key'), ensure_ascii=False)
        with _CACHE_LOCK:
            hit = _CACHE.get(key)
            if hit and time.time() - hit[0] < TTL_S:
                return copy.deepcopy(hit[1])
    for wait in (*waits, None):
        with span('amap', url.rsplit('/v3/', 1)[-1]):
            response = client.get(url, params=params)
            response.raise_for_status()
            data = response.json()
        if data.get('info') != BUSY or wait is None:
            if cacheable and data.get('status') == '1':
                with _CACHE_LOCK:
                    _CACHE[key] = [time.time(), copy.deepcopy(data)]
            return data
        time.sleep(wait)
