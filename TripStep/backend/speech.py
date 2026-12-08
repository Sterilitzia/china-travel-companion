"""Read-aloud audio made on the server with Microsoft Edge's online voices (edge-tts).

Browsers often have no Chinese voice (Linux, many Android phones), so the
"Read" buttons fetch an MP3 from here and fall back to the browser voice if
this fails. The text is sent to Microsoft's speech service.
"""
import asyncio
import os
from collections import OrderedDict

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

router = APIRouter(prefix='/api', tags=['speech'])

VOICES = {'zh': 'zh-CN-XiaoxiaoNeural', 'en': 'en-US-AriaNeural'}
MAX_CHARS = 400
TIMEOUT_S = 12
_CACHE: OrderedDict = OrderedDict()
_CACHE_SIZE = 64


def _proxy():
    """edge-tts (aiohttp) ignores proxy env vars and only speaks HTTP proxies."""
    for key in ('https_proxy', 'HTTPS_PROXY', 'http_proxy', 'HTTP_PROXY'):
        value = os.getenv(key, '')
        if value.startswith('http'):
            return value
    return None


async def synthesize(text, voice):
    import edge_tts  # imported here so the app still starts without it
    audio = bytearray()
    async for chunk in edge_tts.Communicate(text, voice, proxy=_proxy()).stream():
        if chunk['type'] == 'audio':
            audio += chunk['data']
    return bytes(audio)


@router.get('/tts')
async def tts(text: str = Query(min_length=1, max_length=MAX_CHARS), lang: str = Query(default='zh', max_length=8)):
    voice = VOICES.get(lang.split('-')[0].lower())
    if not voice:
        raise HTTPException(400, 'Unsupported language')
    key = (voice, text.strip())
    audio = _CACHE.get(key)
    if audio is None:
        try:
            audio = await asyncio.wait_for(synthesize(key[1], voice), TIMEOUT_S)
        except Exception as e:
            raise HTTPException(502, f'Speech service unavailable: {type(e).__name__}')
        if not audio:
            raise HTTPException(502, 'Speech service returned no audio')
        _CACHE[key] = audio
        while len(_CACHE) > _CACHE_SIZE:
            _CACHE.popitem(last=False)
    else:
        _CACHE.move_to_end(key)
    return Response(audio, media_type='audio/mpeg', headers={'Cache-Control': 'private, max-age=86400'})
