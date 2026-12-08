"""One Python process, no Node build and no global package mutation."""
import argparse
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import threading
import webbrowser

ROOT=Path(__file__).resolve().parent
DEPS=ROOT/'.runtime/python-deps'
if DEPS.is_dir():sys.path.insert(0,str(DEPS))

def main():
    parser=argparse.ArgumentParser(description='TripStep local demo')
    parser.add_argument('--port',type=int,default=int(os.getenv('TRIPSTEP_PORT','8765')))
    parser.add_argument('--no-browser',action='store_true')
    args=parser.parse_args()
    if not (1<=args.port<=65535):parser.error('Port must be between 1 and 65535')
    missing=[m for m in ['fastapi','uvicorn','dotenv','openai','PIL','httpx','pypinyin'] if not importlib.util.find_spec(m)]
    if missing:
        print('首次运行，正在为 TripStep 单独安装依赖……',flush=True)
        DEPS.mkdir(parents=True,exist_ok=True)
        subprocess.run([sys.executable,'-m','pip','install','--disable-pip-version-check','--target',str(DEPS),'-r',str(ROOT/'requirements.txt')],check=True)
        env=os.environ.copy();env['PYTHONPATH']=str(DEPS)+os.pathsep+env.get('PYTHONPATH','')
        raise SystemExit(subprocess.call([sys.executable,str(__file__),*sys.argv[1:]],env=env))
    url=f'http://127.0.0.1:{args.port}'
    print(f'TripStep: {url}\n请在实际商家或官方渠道完成下单和支付。Ctrl+C 停止服务。',flush=True)
    if not args.no_browser:threading.Timer(1.2,lambda:webbrowser.open(url)).start()
    import uvicorn
    uvicorn.run('backend.app:app',host='127.0.0.1',port=args.port,log_level='warning')

if __name__=='__main__':main()
