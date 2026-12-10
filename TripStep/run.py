"""One Python process, no Node build and no global package mutation."""
import argparse
import importlib.util
import ipaddress
import os
import re
import shutil
import socket
from pathlib import Path
import subprocess
import sys
import threading
import webbrowser
import io
import urllib.request
import zipfile

ROOT=Path(__file__).resolve().parent
DEPS=ROOT/'.runtime/python-deps'
if DEPS.is_dir():sys.path.insert(0,str(DEPS))

CERTS=ROOT/'.runtime/certs'
# Model answers (English names, notices, dish checks) and place lookups are kept here across restarts; see backend/cache.py
os.environ.setdefault('TRIPSTEP_CACHE_DIR',str(ROOT/'.runtime/cache'))

def lan_ips():
    """IPv4 addresses a phone on the same wifi can reach (skips loopback, link-local and proxy TUN ranges)."""
    found=set()
    for cmd in (['ip','-4','-o','addr','show'],['ifconfig']):
        if shutil.which(cmd[0]):
            out=subprocess.run(cmd,capture_output=True,text=True).stdout
            found.update(re.findall(r'inet (?:addr:)?(\d+\.\d+\.\d+\.\d+)',out));break
    for probe in ('10.255.255.255','192.168.255.255','172.31.255.255'):
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:s.connect((probe,9));found.add(s.getsockname()[0])
        except OSError:pass
    def usable(ip):
        a=ipaddress.ip_address(ip)
        return a.is_private and not a.is_loopback and not a.is_link_local and a not in ipaddress.ip_network('198.18.0.0/15')
    return sorted(ip for ip in found if usable(ip))

def ensure_certs(ips):
    """Local CA (made once, installed on the phone once) + a server certificate for the current IPs."""
    if not shutil.which('openssl'):raise SystemExit('--lan needs openssl to make the HTTPS certificate.')
    CERTS.mkdir(parents=True,exist_ok=True)
    ca_key,ca_crt,key,crt,sans=(CERTS/n for n in ('ca.key','ca.crt','server.key','server.crt','server.sans'))
    run=lambda *a:subprocess.run(['openssl',*map(str,a)],check=True,capture_output=True)
    if not (ca_key.exists() and ca_crt.exists()):
        run('req','-x509','-newkey','rsa:2048','-nodes','-keyout',ca_key,'-out',ca_crt,'-days','825','-subj','/CN=TripStep local demo CA',
            '-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign')
        for f in (crt,sans):f.unlink(missing_ok=True)
    want=','.join(['DNS:localhost','IP:127.0.0.1',*('IP:'+ip for ip in ips)])
    if not (key.exists() and crt.exists() and sans.exists() and sans.read_text()==want):
        ext=CERTS/'server.ext';csr=CERTS/'server.csr'
        ext.write_text(f'subjectAltName={want}\nbasicConstraints=CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\n')
        run('req','-newkey','rsa:2048','-nodes','-keyout',key,'-out',csr,'-subj','/CN=TripStep')
        run('x509','-req','-in',csr,'-CA',ca_crt,'-CAkey',ca_key,'-CAcreateserial','-out',crt,'-days','397','-sha256','-extfile',ext)
        sans.write_text(want);csr.unlink(missing_ok=True)
    for f in (ca_key,key):os.chmod(f,0o600)
    return key,crt

FONT=ROOT/'web/assets/satoshi.woff2'
FONT_ZIP='https://api.fontshare.com/v2/fonts/download/satoshi'

def ensure_font():
    """Satoshi is free to use but may not be shared through a repo (ITF Free Font License), so fetch it once from Fontshare.
    Without it the app falls back to Manrope."""
    if FONT.is_file():return
    try:
        with urllib.request.urlopen(urllib.request.Request(FONT_ZIP,headers={'User-Agent':'Mozilla/5.0'}),timeout=20) as r:data=r.read()
        name=next(n for n in zipfile.ZipFile(io.BytesIO(data)).namelist() if n.endswith('/Satoshi-Variable.woff2'))
        FONT.write_bytes(zipfile.ZipFile(io.BytesIO(data)).read(name))
        print('Downloaded the Satoshi font from Fontshare.',flush=True)
    except Exception as error:
        print(f'Could not download the Satoshi font ({type(error).__name__}); using Manrope until the next start.',flush=True)


def main():
    parser=argparse.ArgumentParser(description='TripStep local demo')
    parser.add_argument('--port',type=int,default=int(os.getenv('TRIPSTEP_PORT','8765')))
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--lan',action='store_true',help='serve over HTTPS on the wifi address so a phone can open it')
    args=parser.parse_args()
    if not (1<=args.port<=65535):parser.error('Port must be between 1 and 65535')
    missing=[m for m in ['fastapi','uvicorn','dotenv','openai','PIL','httpx','pypinyin'] if not importlib.util.find_spec(m)]
    if missing:
        print('首次运行，正在为 TripStep 单独安装依赖……',flush=True)
        DEPS.mkdir(parents=True,exist_ok=True)
        subprocess.run([sys.executable,'-m','pip','install','--disable-pip-version-check','--target',str(DEPS),'-r',str(ROOT/'requirements.txt')],check=True)
        env=os.environ.copy();env['PYTHONPATH']=str(DEPS)+os.pathsep+env.get('PYTHONPATH','')
        raise SystemExit(subprocess.call([sys.executable,str(__file__),*sys.argv[1:]],env=env))
    ensure_font()
    tls={}
    if args.lan:
        ips=lan_ips()
        if not ips:raise SystemExit('No wifi/LAN address found. Connect to wifi (or a phone hotspot) first.')
        key,crt=ensure_certs(ips)
        tls={'ssl_keyfile':str(key),'ssl_certfile':str(crt)}
        url=f'https://127.0.0.1:{args.port}'
        print('TripStep on your wifi (HTTPS). Open on the phone:',*(f'  https://{ip}:{args.port}' for ip in ips),
              'No-warning setup (once per phone): open',*(f'  https://{ip}:{args.port}/tripstep-ca.crt' for ip in ips[:1]),
              '  and install/trust it. Anyone on this wifi can reach the app while it runs.',sep='\n',flush=True)
    else:
        url=f'http://127.0.0.1:{args.port}'
        print(f'TripStep: {url}',flush=True)
    print('请在实际商家或官方渠道完成下单和支付。Ctrl+C 停止服务。',flush=True)
    if not args.no_browser:threading.Timer(1.2,lambda:webbrowser.open(url)).start()
    import uvicorn
    uvicorn.run('backend.app:app',host='0.0.0.0' if args.lan else '127.0.0.1',port=args.port,log_level='warning',**tls)

if __name__=='__main__':main()
