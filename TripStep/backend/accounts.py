"""Local account storage. Sessions are opaque, revocable, and never stored in cleartext."""
import hashlib, hmac, json, secrets, sqlite3, time, uuid
from fastapi import APIRouter, Cookie, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from .config import ROOT
from .store import Store
import os

router=APIRouter(prefix='/api/account',tags=['account'])
db=Store(os.getenv('TRIPSTEP_DB') or ROOT/'.runtime/tripstep.db')
with db.connect() as c:
    c.executescript('''CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE, salt BLOB NOT NULL, password_hash BLOB NOT NULL, created_at INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires INTEGER NOT NULL, FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE);
    CREATE TABLE IF NOT EXISTS login_attempts(username TEXT PRIMARY KEY, failures INTEGER NOT NULL, next_allowed INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS real_tasks(id TEXT PRIMARY KEY, user_id TEXT NOT NULL, body TEXT NOT NULL, updated INTEGER NOT NULL, FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE);
    ''')

class Credentials(BaseModel):
    username:str=Field(min_length=3,max_length=40,pattern=r'^[a-zA-Z0-9_.-]+$')
    password:str=Field(min_length=10,max_length=128)
    @field_validator('username')
    @classmethod
    def lower(cls,v):return v.lower()

def digest(password,salt):return hashlib.pbkdf2_hmac('sha256',password.encode('utf-8'),salt,600_000)
def token_hash(token):return hashlib.sha256(token.encode()).hexdigest()
def user_for_token(token):
    if not token or len(token)>200:return None
    with db.connect() as c:
        row=c.execute('SELECT users.id,users.username FROM sessions JOIN users ON users.id=sessions.user_id WHERE token_hash=? AND expires>?',(token_hash(token),int(time.time()))).fetchone()
        return {'id':row[0],'username':row[1]} if row else None
def require_user(request:Request):
    user=user_for_token(request.cookies.get('tripstep_session'))
    if not user:raise HTTPException(401,'Please sign in / 请先登录')
    return user
def issue(response,user_id,old_token=None):
    token=secrets.token_urlsafe(32);expires=int(time.time())+7*86400
    with db.connect() as c:
        if old_token:c.execute('DELETE FROM sessions WHERE token_hash=?',(token_hash(old_token),))
        c.execute('DELETE FROM sessions WHERE expires<?',(int(time.time()),))
        c.execute('INSERT INTO sessions VALUES(?,?,?)',(token_hash(token),user_id,expires))
    response.set_cookie('tripstep_session',token,httponly=True,samesite='strict',secure=False,max_age=7*86400,path='/')

@router.post('/register',status_code=201)
def register(data:Credentials,response:Response,request:Request):
    salt=secrets.token_bytes(16);user_id=str(uuid.uuid4());value=digest(data.password,salt)
    try:
        with db.connect() as c:c.execute('INSERT INTO users VALUES(?,?,?,?,?)',(user_id,data.username,salt,value,int(time.time())))
    except sqlite3.IntegrityError:raise HTTPException(409,'Username already exists / 用户名已存在')
    issue(response,user_id,request.cookies.get('tripstep_session'))
    return {'username':data.username,'id':user_id}

@router.post('/login')
def login(data:Credentials,response:Response,request:Request):
    now=int(time.time())
    with db.connect() as c:
        attempt=c.execute('SELECT failures,next_allowed FROM login_attempts WHERE username=?',(data.username,)).fetchone()
        if attempt and attempt[1]>now:raise HTTPException(429,'Too many attempts. Try again later / 尝试过多，请稍后重试')
        row=c.execute('SELECT id,salt,password_hash FROM users WHERE username=?',(data.username,)).fetchone()
        calculated=digest(data.password,row[1] if row else b'\0'*16)
        valid=bool(row and hmac.compare_digest(calculated,row[2]))
        if not valid:
            failures=(attempt[0] if attempt else 0)+1
            c.execute('INSERT OR REPLACE INTO login_attempts VALUES(?,?,?)',(data.username,failures,now+(min(300,2**min(failures,8)) if failures>=5 else 0)))
        else:c.execute('DELETE FROM login_attempts WHERE username=?',(data.username,))
    if not valid:raise HTTPException(401,'Invalid username or password / 用户名或密码错误')
    issue(response,row[0],request.cookies.get('tripstep_session'))
    return {'id':row[0],'username':data.username}

@router.get('/me')
def me(request:Request):return require_user(request)

@router.post('/logout')
def logout(request:Request,response:Response):
    token=request.cookies.get('tripstep_session')
    if token:
        with db.connect() as c:c.execute('DELETE FROM sessions WHERE token_hash=?',(token_hash(token),))
    response.delete_cookie('tripstep_session',path='/')
    return {'ok':True}
