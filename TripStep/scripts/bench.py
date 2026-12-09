"""Speed benchmark: the demo's fixed questions, timed end to end with where the time went (Server-Timing).

    ../.venv/bin/python scripts/bench.py --label before          # starts its own server, runs everything 3 times
    ../.venv/bin/python scripts/bench.py --label after --repeat 3   # three full runs, medians (model replies vary a lot)
    ../.venv/bin/python scripts/bench.py --compare before after  # table of the two saved runs
    ../.venv/bin/python scripts/bench.py --warm https://127.0.0.1:8443  # before a demo: ask everything once on the live server

Three numbers per step:
  first  - run 1 on a fresh server with empty caches (nothing ever asked before)
  warm   - median of the later runs on that server
  restart - one run after restarting the server with the caches the first server saved (rehearse, restart, go on stage) Needs .env (model + Amap keys) and three
local files in .runtime/bench/ (kept out of git): menu.jpg (a menu photo), screen.jpg (an app screenshot) and
voice.wav (16 kHz speech). Steps whose file is missing are skipped. Results: .runtime/bench/<label>.json
"""
import argparse
import base64
import json
import os
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / '.runtime' / 'bench'
PEOPLES_SQUARE, LUJIAZUI = '121.475164,31.228816', '121.499740,31.239853'


def data_url(path, kind):
    return f'data:{kind};base64,' + base64.b64encode(path.read_bytes()).decode()


def steps():
    """(name, what it is in the demo, method, path, body or params). Fixed inputs, in demo order."""
    out = [
        ('chat', 'Understand "People\'s Square to the Bund"', 'POST', '/api/chat/turn',
         {'text': "How do I get from People's Square to the Bund?", 'language': 'en'}),
        ('places', 'Map search, English names', 'GET', '/api/chat/places', {'keyword': '人民广场', 'city': '上海', 'lang': 'en'}),
        ('route', 'Metro routes, English, with exits', 'POST', '/api/chat/routes',
         {'origin': PEOPLES_SQUARE, 'destination': LUJIAZUI, 'city': '上海', 'mode': 'transit', 'language': 'en'}),
        ('hotel', 'Find "Jing An Shangri-La"', 'GET', '/api/chat/hotel', {'q': 'jing an shangri-la', 'city': '上海', 'lang': 'en'}),
        ('here', 'Where am I (GPS → place)', 'GET', '/api/chat/here', {'lat': 31.2985, 'lon': 121.4990}),
    ]
    if (BENCH / 'menu.jpg').is_file():
        out.append(('menu_read', 'Read a menu photo', 'POST', '/api/menu/read', {'image': data_url(BENCH / 'menu.jpg', 'image/jpeg')}))
        out.append(('menu_check', 'Check dishes for a peanut allergy', 'POST', '/api/menu/check', 'menu_items'))
    if (BENCH / 'screen.jpg').is_file():
        out.append(('screen', 'Screen guide: what to tap', 'POST', '/api/screen',
                    {'image': data_url(BENCH / 'screen.jpg', 'image/jpeg'), 'goal': 'order a bowl of noodles', 'lang': 'en'}))
    if (BENCH / 'voice.wav').is_file():
        out.append(('voice', 'Voice → text', 'POST', '/api/stt', {'audio': data_url(BENCH / 'voice.wav', 'audio/wav')}))
    out.append(('tts', 'Read the address aloud', 'GET', '/api/tts', {'text': '师傅您好，请送我到静安香格里拉大酒店', 'lang': 'zh'}))
    return out


def server_timing(value):
    out = {}
    for part in filter(None, (p.strip() for p in (value or '').split(','))):
        name, *attrs = part.split(';')
        for a in attrs:
            if a.startswith('dur='):
                out[name] = float(a[4:])
    return out


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def start_server(tmp):
    port = free_port()
    env = {**os.environ, 'TRIPSTEP_DB': str(Path(tmp) / 'bench.db'), 'TRIPSTEP_CACHE_DIR': str(Path(tmp) / 'cache')}
    proc = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'backend.app:app', '--port', str(port), '--log-level', 'warning'],
                            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=open(Path(tmp) / 'server.log', 'w'))
    base = f'http://127.0.0.1:{port}'
    for _ in range(120):
        try:
            if httpx.get(base + '/api/health', timeout=1, trust_env=False).status_code == 200:
                return proc, base
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    proc.kill()
    raise SystemExit('server did not start; see ' + str(Path(tmp) / 'server.log'))


def call(client, name, method, path, body):
    began = time.perf_counter()
    try:
        r = client.request(method, path, **({'json': body} if method == 'POST' else {'params': body}))
    except httpx.HTTPError as error:
        r = httpx.Response(599, text=str(error))
    wall = (time.perf_counter() - began) * 1000
    print(f'  {name:11} {wall / 1000:5.1f} s  {r.status_code}  {r.headers.get("server-timing", "")}', flush=True)
    return r, {'ms': round(wall), 'status': r.status_code, 'stages': server_timing(r.headers.get('server-timing'))}


def run(label, rounds, repeat=1):
    passes = [one_pass(rounds) for _ in range(repeat)]
    results = {}
    for name in passes[-1]:
        rows = [p[name] for p in passes if name in p]
        med = lambda k: statistics.median([r[k] for r in rows if r.get(k) is not None]) if any(r.get(k) is not None for r in rows) else None
        results[name] = {**rows[-1], 'first_ms': med('first_ms'), 'restart_ms': med('restart_ms'), 'warm_ms': med('warm_ms'),
                         'ok': all(r['ok'] for r in rows), 'passes': [{k: r.get(k) for k in ('first_ms', 'restart_ms', 'warm_ms')} for r in rows]}
    out = {'label': label, 'at': time.strftime('%Y-%m-%d %H:%M'), 'rounds': rounds, 'repeat': repeat, 'steps': results}
    BENCH.mkdir(parents=True, exist_ok=True)
    (BENCH / f'{label}.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    table([out])


def warm(base):
    """Ask every demo question once on a running server, so the answers are cached before going on stage."""
    menu_items = None
    with httpx.Client(base_url=base.rstrip('/'), timeout=120, trust_env=False, verify=False) as client:
        for name, what, method, path, payload in steps():
            if payload == 'menu_items':
                if not menu_items:
                    continue
                payload = {'items': [{'zh': r['zh'], 'price': r.get('price')} for r in menu_items[:30]], 'allergies': ['peanut']}
            r, _ = call(client, name, method, path, payload)
            if name == 'menu_read' and r.status_code == 200:
                menu_items = r.json().get('items')


def one_pass(rounds):
    results, menu_items = {}, None

    def body_for(payload):
        if payload != 'menu_items':
            return payload
        return {'items': [{'zh': r['zh'], 'price': r.get('price')} for r in (menu_items or [])[:30]], 'allergies': ['peanut']}

    with tempfile.TemporaryDirectory() as tmp:
        proc, base = start_server(tmp)
        time.sleep(3)  # let the OCR model finish loading in the background, as it does before a demo
        try:
            with httpx.Client(base_url=base, timeout=120, trust_env=False) as client:
                for name, what, method, path, payload in steps():
                    if payload == 'menu_items' and not menu_items:
                        continue
                    runs = []
                    for _ in range(rounds):
                        r, row = call(client, name, method, path, body_for(payload))
                        if name == 'menu_read' and r.status_code == 200:
                            menu_items = r.json().get('items')
                        runs.append(row)
                    warm = [x['ms'] for x in runs[1:] if x['status'] < 400]
                    results[name] = {'what': what, 'first_ms': runs[0]['ms'], 'warm_ms': statistics.median(warm) if warm else None,
                                     'first_stages': runs[0]['stages'], 'ok': all(x['status'] < 400 for x in runs), 'runs': runs}
        finally:
            proc.terminate()
            proc.wait(10)
        print('  -- restart with the saved caches --')
        proc, base = start_server(tmp)
        time.sleep(3)
        try:
            with httpx.Client(base_url=base, timeout=120, trust_env=False) as client:
                for name, what, method, path, payload in steps():
                    if name in results:
                        _, row = call(client, name, method, path, body_for(payload))
                        results[name].update(restart_ms=row['ms'], restart_stages=row['stages'], ok=results[name]['ok'] and row['status'] < 400)
        finally:
            proc.terminate()
            proc.wait(10)
    return results


def sec(ms):
    return '—' if ms is None else f'{ms / 1000:.1f} s'


def table(runs):
    names = list(dict.fromkeys(n for r in runs for n in r['steps']))
    cols = [(r, c) for r in runs for c in ('first', 'restart', 'warm')]
    print('\n| Step | ' + ' | '.join(f'{r["label"]} {c}' for r, c in cols) + ' | Where the first-time wait goes (last run) |')
    print('|' + '---|' * (len(cols) + 2))
    for n in names:
        last = next((r['steps'][n] for r in reversed(runs) if n in r['steps']), {})
        cells = []
        for r, c in cols:
            s = r['steps'].get(n) or {}
            cells.append(sec(s.get(f'{c}_ms')) + (' ⚠' if c == 'first' and s and not s['ok'] else ''))
        where = ', '.join(f'{k} {v / 1000:.1f}s' for k, v in last.get('first_stages', {}).items() if k != 'total' and v >= 50)
        print(f'| {last.get("what", n)} | ' + ' | '.join(cells) + f' | {where} |')
    for r in runs:
        print(f'\n{r["label"]}: {r["at"]}, {r["rounds"]} runs per step, median of {r.get("repeat", 1)} full run(s)')
    print('first = nothing asked before; restart = after a server restart, things asked before (rehearsal); warm = asked again')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--label', default='run')
    ap.add_argument('--rounds', type=int, default=3)
    ap.add_argument('--repeat', type=int, default=1)
    ap.add_argument('--compare', nargs='+')
    ap.add_argument('--warm', metavar='URL')
    a = ap.parse_args()
    if a.warm:
        warm(a.warm)
    elif a.compare:
        table([json.loads((BENCH / f'{label}.json').read_text()) for label in a.compare])
    else:
        run(a.label, a.rounds, a.repeat)
