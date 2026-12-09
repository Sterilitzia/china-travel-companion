"""How a visitor gets through the metro gate on their first ride, per city, with the source of every item.

Facts live in data/metro_gate.json. Cities with an official page get those options first; every city then gets the
common options (Alipay QR, ticket machine, counter, bag check) it does not already have, marked as unconfirmed
(source None) so the app can say "not from an official source".
"""
import json
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / 'data' / 'metro_gate.json'


@lru_cache(maxsize=1)
def _data():
    return json.loads(DATA.read_text(encoding='utf-8'))


def _city(name):
    low = (name or '').strip().lower()
    for key, city in _data()['cities'].items():
        if low and (city['zh'] in low or key in low.replace(' ', '')):
            return key, city
    return None, None


def _with_source(item, sources):
    """'source' in the data is one id, a list of ids or null → 'sources': [{id, title, url, published_at}] ([] = unconfirmed)."""
    out = {k: v for k, v in item.items() if k != 'source'}
    ids = item.get('source') or []
    out['sources'] = [{**sources[i], 'id': i} for i in ([ids] if isinstance(ids, str) else ids)]
    return out


def metro_gate(city, today=None):
    data = _data()
    sources, common = data['sources'], data['common']
    key, known = _city(city)
    options = list(known['options']) if known else []
    have = {o['id'] for o in options}
    options += [common[k] for k in ('qr', 'ticket', 'counter') if k not in have]
    security = (known or {}).get('security') or common['security']
    checked = date.fromisoformat(data['checked_at'])
    today = today or date.today()
    return {
        'city': key, 'city_en': known['en'] if known else None,
        'options': [_with_source(o, sources) for o in options],
        'security': _with_source(security, sources),
        'checked_at': data['checked_at'],
        'stale': today > checked + timedelta(days=data['review_after_days']),
    }
