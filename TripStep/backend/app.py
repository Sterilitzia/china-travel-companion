import json
import re
import os
from pathlib import Path
from urllib.parse import urlsplit
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from typing import Literal
from pydantic import BaseModel, Field
from .config import ROOT, settings
from .models import TaskInput, EventInput
from .store import Store, Conflict, NotFound
from .engine import TransitionError, CATALOG, RULES
from .intent import llm_proposal

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(_app):
    import threading
    from .screen import warm_up
    def warm():
        warm_up()  # load the OCR model now, not on the first screenshot
        import openai  # noqa: F401  (0.5 s on the first model call otherwise)
    threading.Thread(target=warm,daemon=True).start()
    yield

app=FastAPI(title='TripStep Action Agent',version='1.0.0',lifespan=lifespan)
store=Store(os.getenv('TRIPSTEP_DB') or ROOT/'.runtime/tripstep.db')
from .accounts import router as accounts_router
from .live import router as live_router
from .chat import router as chat_router
from .speech import router as speech_router
from .screen import router as screen_router
app.include_router(accounts_router)
app.include_router(live_router)
app.include_router(chat_router)
app.include_router(speech_router)
app.include_router(screen_router)

@app.middleware('http')
async def timed(request:Request,call_next):
    # Server-Timing: where the time went (Amap, models, OCR); see backend/timing.py and scripts/bench.py
    if not request.url.path.startswith('/api'):return await call_next(request)
    import time
    from . import timing
    spans=timing.start();began=time.perf_counter()
    response=await call_next(request)
    total=(time.perf_counter()-began)*1000
    response.headers['Server-Timing']=timing.header(spans,total)
    timing.log(request.method,request.url.path,response.status_code,spans,total)
    return response

@app.middleware('http')
async def local_guard(request:Request,call_next):
    if request.method in ('POST','DELETE','PUT','PATCH'):
        origin=request.headers.get('origin')
        if origin and urlsplit(origin).netloc != request.headers.get('host'):
            return JSONResponse({'detail':'Cross-origin writes are disabled'},status_code=403)
        if int(request.headers.get('content-length','0') or 0)>9_000_000:
            return JSONResponse({'detail':'Request too large'},status_code=413)
    response=await call_next(request)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['Cache-Control']='no-store' if request.url.path.startswith('/api') else 'no-cache'
    return response

@app.exception_handler(NotFound)
async def not_found(request,exc):return JSONResponse({'detail':str(exc)},status_code=404)
@app.exception_handler(Conflict)
async def conflict(request,exc):return JSONResponse({'detail':str(exc)},status_code=409)
@app.exception_handler(TransitionError)
async def transition(request,exc):return JSONResponse({'detail':str(exc)},status_code=422)

@app.get('/tripstep-ca.crt',include_in_schema=False)
def local_ca():
    # Public half of the local demo CA made by `run.py --lan`, so a phone can install it once.
    path=ROOT/'.runtime/certs/ca.crt'
    if not path.is_file():raise HTTPException(404,'No local certificate. Start with: python run.py --lan')
    return FileResponse(path,media_type='application/x-x509-ca-cert',filename='tripstep-ca.crt')

@app.get('/api/health')
def health():
    conf=settings()
    return {'service':'TripStep','version':'1.1.0','mode':'assisted_real','llm_configured':bool(conf['LLM_API_KEY']),
        'llm_model':conf['LLM_MODEL'],'timezone':'Asia/Shanghai','real_booking':False,'real_payment':False,
        'live_map':bool(conf['AMAP_KEY']),'catalog':'fixed_demo_fixtures'}

@app.get('/api/knowledge')
def knowledge():
    from .engine import rules_for
    rules={r['id']:r for s in ('food','ticket','transport') for r in rules_for(s)}
    return {'rules':list(rules.values()),'catalog_notice':CATALOG['notice']}

@app.post('/api/tasks')
def create_task(data:TaskInput):
    proposal=None;warning=None
    if data.use_llm:
        conf=settings()
        if conf['LLM_API_KEY']:
            try:proposal=llm_proposal(data.text,conf)
            except Exception:warning='Model unavailable or invalid output; local rules used / 模型不可用或输出无效，已降级本地规则'
        else:warning='No model key configured; local rules used / 未配置模型密钥，使用本地规则'
    return store.create(data,proposal,warning)

@app.get('/api/tasks/{id}')
def get_task(id:str):return store.get(id)

@app.post('/api/tasks/{id}/events')
def task_event(id:str,event:EventInput):return store.event(id,event)

@app.get('/api/profiles/{id}')
def get_profile(id:str):return store.profile(id)

@app.delete('/api/profiles/{id}')
def forget_profile(id:str):
    store.delete_profile(id)
    return {'deleted':True}

class ImageInput(BaseModel):
    image: str=Field(max_length=8_100_000)

def drop_fragments(rows):
    """Remove cut-off copies (\"水晶虾\" with no price when \"水晶虾饺 200\" was also read)."""
    def has_price(r):return bool(re.search(r'[0-9]',str(r.get('price') or '')))
    names=[r['zh'] for r in rows]
    return [r for r in rows if has_price(r) or not any(n!=r['zh'] and n.startswith(r['zh']) for n in names)]

@app.post('/api/menu/read')
def read_menu(data:ImageInput):
    from .legacy.menu import decode_image, ocr_menu_items, MENU_OCR_MODELS_DEFAULT
    if not data.image.startswith(('data:image/png;base64,','data:image/jpeg;base64,','data:image/webp;base64,')) or decode_image(data.image) is None:
        raise HTTPException(422,'Invalid image. Use JPEG/PNG/WebP under 6 MB and 24 megapixels / 图片无效或过大')
    conf=settings()
    if not conf['LLM_API_KEY']:raise HTTPException(503,'Menu vision requires a model key. Enter menu items manually / 视觉识别需要模型密钥，可手动录入')
    from .llm import make_client
    client=make_client(conf,25)
    models=tuple(m.strip() for m in conf['MENU_OCR_MODELS'].split(',') if m.strip()) or MENU_OCR_MODELS_DEFAULT
    from .menu_check import prefetch
    rows=[];partial=False;sent=0
    from .timing import span
    try:
      with span('model','menu-read'):
        for item in ocr_menu_items(client,models[:2],data.image):
            if 'zh' in item:
                rows.append(item)
                if len(rows)-sent>=6:prefetch([r['zh'] for r in rows[sent:]],conf);sent=len(rows)  # check dishes while the rest is read
                if len(rows)>=60:partial=True;break
    except Exception:
        if not rows:raise HTTPException(502,'Vision unavailable. Retry or enter manually / 视觉服务不可用，请重试或手动输入')
        partial=True
    rows=drop_fragments(rows)
    prefetch([r['zh'] for r in rows],conf)
    return {'items':rows,'partial':partial,'source':'model_transcription_unverified',
        'warning':'Confirm each name and CNY price before planning. Ingredients, allergy safety, time and payment acceptance are unknown / 请核对菜名与人民币价格，配料及过敏安全、耗时、支付能力未知'}

class MenuDish(BaseModel):
    zh:str=Field(min_length=1,max_length=80)
    price:str|None=Field(default=None,max_length=80)
    en:str|None=Field(default=None,max_length=120)
    qty:int=Field(default=1,ge=1,le=20)
    flags:list[dict]=Field(default_factory=list,max_length=20)
    spicy:int=Field(default=0,ge=0,le=3)

Diet=Literal['vegetarian','vegan','halal_confirmation','no_pork','no_beef','no_lamb','no_chicken','no_duck','no_fish','no_shellfish','no_offal']

class MenuCheck(BaseModel):
    items:list[MenuDish]=Field(min_length=1,max_length=60)
    allergies:list[str]=Field(default_factory=list,max_length=15)
    dietary:list[Diet]=Field(default_factory=list,max_length=11)
    spice:int|None=Field(default=None,ge=0,le=3)  # hottest the visitor wants: 0 not spicy, 1 mild, 2 medium, 3 / None anything

@app.post('/api/menu/check')
def menu_check(data:MenuCheck):
    """English, ingredient tags and diet flags for each dish (model suggests tags, code flags them)."""
    from .menu_check import check_items
    from .intent import normalize_allergen
    from .legacy.menu import format_price_en
    allergies=list(dict.fromkeys(normalize_allergen(a)[:40] for a in data.allergies if a.strip()))
    from .timing import span
    with span('model','menu-check'):
        items=check_items([{'zh':i.zh,'price':i.price} for i in data.items],allergies,list(data.dietary),settings(),data.spice)
    for i in items:
        try:i['price_en']=format_price_en(i['price']) if i.get('price') else None
        except Exception:i['price_en']=i.get('price')
    return {'items':items,'allergies':allergies,'dietary':list(data.dietary),'spice':data.spice,
        'note_en':'Flags are guesses from the dish name. The order card asks staff to confirm.',
        'note_zh':'标记是根据菜名推测的，点餐卡会请店员确认。'}

@app.post('/api/menu/order')
def menu_order(data:MenuCheck):
    from .menu_check import order_card
    from .intent import normalize_allergen
    allergies=list(dict.fromkeys(normalize_allergen(a)[:40] for a in data.allergies if a.strip()))
    return order_card([i.model_dump() for i in data.items],allergies,list(data.dietary),data.spice)

@app.get('/api/evaluation')
def evaluation():
    path=ROOT/'evaluation/results.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {'status':'not_run'}

@app.get('/')
def home():return FileResponse(ROOT/'web/index.html')

app.mount('/',StaticFiles(directory=ROOT/'web'),name='web')
