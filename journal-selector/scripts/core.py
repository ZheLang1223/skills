"""Shared settings, local evidence cache and HTTPS requests."""
import datetime as dt
import hashlib
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HOME = Path(os.environ.get('JOURNAL_SELECTOR_HOME') or Path.home()/'.journal-selector')
CONFIG = HOME/'config.json'
DEFAULT = dict(default_output_dir=None, polite_email=None, worker='auto',min_items=5,min_chars=6000,
               days=dict(identity=180,profile=30,works=7,risk=7,policy=30),
               fetch_skill=None)
REFRESH = False

def settings():
    return {**DEFAULT, **(json.loads(CONFIG.read_text(encoding='utf-8')) if CONFIG.exists() else {})}

def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=path.parent,delete=False) as f:
        f.write(data)
    os.replace(f.name,path)

def dump(path,obj):
    write(path,json.dumps(obj,ensure_ascii=False,indent=2)+'\n')

def require(value,msg):
    if not value:
        raise ValueError(msg)
    return value

def norm(s):
    return re.sub(r'[\W_]+','',(s or '').casefold())

def date():
    return dt.date.today().isoformat()

def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()

def failure(e):
    if isinstance(e,urllib.error.HTTPError):
        return 'HTTP_'+str(e.code)
    return str(e)[:250] if type(e)==ValueError else type(e).__name__

def remote(base,params=None,kind='works'):
    params = {k:v for k,v in (params or {}).items() if v is not None}
    url = base+('?' + urllib.parse.urlencode(sorted(params.items())) if params else '')
    cfg = settings()
    file = HOME/'cache'/(digest(url)+'.json')
    saved = None
    if file.exists():
        try:
            saved = json.loads(file.read_text(encoding='utf-8'))
            if not REFRESH and time.time()-saved['time'] < 86400*cfg['days'][kind]:
                return saved['data'],saved['source']
        except (ValueError,KeyError):
            saved = None
    actual = url
    if base.startswith('https://api.openalex.org/') and os.getenv('OPENALEX_API_KEY'):
        actual += ('&' if params else '?')+urllib.parse.urlencode({'api_key':os.environ['OPENALEX_API_KEY']})
    agent = 'JournalSelector/1.0'
    if cfg.get('polite_email') and 'api.crossref.org/' in base:
        agent += ' (mailto:'+cfg['polite_email']+')'
    for i in range(2):
        try:
            req = urllib.request.Request(actual,headers={'User-Agent':agent,'Accept':'application/json'})
            with urllib.request.urlopen(req,timeout=14) as r:
                data = json.load(r)
            src = dict(url=url,checked=date(),ref=file.stem)
            dump(file,dict(data=data,time=time.time(),source=src))
            return data,src
        except Exception as exc:
            err = failure(exc)
            if isinstance(exc,urllib.error.HTTPError) and exc.code < 500 and exc.code!=429:
                break
            time.sleep(.8)
    if saved:
        return saved['data'],dict(saved['source'],stale=True,refresh_error=err)
    raise ValueError(err+' '+urllib.parse.urlsplit(base).hostname)

def period(years,end=None):
    require(1<=years<=20,'years must be 1..20')
    stop = dt.date.fromisoformat(end or date())
    try:
        start=stop.replace(year=stop.year-years)
    except ValueError:
        start=stop.replace(year=stop.year-years,day=28)
    return start+dt.timedelta(days=1),stop

def parallel(fn,items):
    from concurrent.futures import ThreadPoolExecutor
    def safe(item):
        try:
            return fn(item)
        except Exception as e:
            return {'error':failure(e),'task':str(item)[:120]}
    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(safe,items))

