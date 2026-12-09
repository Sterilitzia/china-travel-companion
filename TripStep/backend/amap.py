"""Shared Amap Web Service call: the free key allows about 3 requests a second, so a "too many requests" answer
is retried after a short wait instead of failing the place search, route or location lookup."""
import time

BUSY = 'CUQPS_HAS_EXCEEDED_THE_LIMIT'


def get_json(client, url, params, waits=(0.4, 0.8)):
    for wait in (*waits, None):
        response = client.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        if data.get('info') != BUSY or wait is None:
            return data
        time.sleep(wait)
