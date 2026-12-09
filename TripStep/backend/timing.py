"""Where a request's time goes: each Amap call, each model reply, OCR, and the total.

A request gets a fresh list of spans (middleware in app.py). Code wraps slow work in `with span('amap', 'place/text'):`;
the totals per stage come back in the `Server-Timing` response header (readable by scripts/bench.py and the browser's
network panel) and in one log line per request (logger `tripstep.timing`).
Work handed to a thread pool keeps its request when submitted through `carry(fn)`.
"""
import contextvars
import logging
import time
from contextlib import contextmanager

_spans = contextvars.ContextVar('tripstep_spans', default=None)
_log = logging.getLogger('tripstep.timing')


def start():
    spans = []
    _spans.set(spans)
    return spans


@contextmanager
def span(stage, detail=''):
    spans = _spans.get()
    began = time.perf_counter()
    try:
        yield
    finally:
        if spans is not None:
            spans.append((stage, detail, (time.perf_counter() - began) * 1000))


def carry(fn):
    """fn bound to the current request's spans, for ThreadPoolExecutor.submit / map (pool threads may not share the context)."""
    spans = _spans.get()

    def run(*a, **k):
        token = _spans.set(spans)
        try:
            return fn(*a, **k)
        finally:
            _spans.reset(token)
    return run


def summary(spans):
    """{stage: (total ms, count)}. Parallel work is summed, so stages can add up to more than the wall time."""
    out = {}
    for stage, _, ms in spans:
        total, n = out.get(stage, (0.0, 0))
        out[stage] = (total + ms, n + 1)
    return out


def header(spans, total_ms):
    parts = [f'{stage};dur={ms:.0f};desc="{n}x"' for stage, (ms, n) in summary(spans).items()]
    return ', '.join(parts + [f'total;dur={total_ms:.0f}'])


def log(method, path, status, spans, total_ms):
    if not spans:
        return
    detail = ' '.join(f'{s}:{d or "-"}={ms:.0f}ms' for s, d, ms in spans)
    _log.info('%s %s %s %.0fms | %s', method, path, status, total_ms, detail)
