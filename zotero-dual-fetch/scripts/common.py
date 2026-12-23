import json, os, re, socket, ipaddress, time, hashlib
from pathlib import Path
from urllib.parse import urlsplit, urljoin
import requests, yaml
from html.parser import HTMLParser

CFG = yaml.safe_load((Path(__file__).resolve().parents[1]/'config.yaml').read_text('utf8'))
LIMIT = CFG['max_mb'] * 1024**2
ROOT = Path(os.getenv('LOCALAPPDATA') or Path.home()/'.cache')/'zotero-dual-fetch'

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def norm(s):
    return re.sub(r'[\W_]+', '', s.casefold())

def download(url, limit=LIMIT):
    # Never send local Connector data or cookies to remote hosts.
    for _ in range(6):
        u = urlsplit(url)
        require(u.scheme == 'https' and u.hostname and not u.username and u.port in (None,443),
                'unsafe_url')
        for addr in socket.getaddrinfo(u.hostname,443):
            require(ipaddress.ip_address(addr[4][0]).is_global, 'private_host')
        with requests.get(url, stream=True, allow_redirects=False,
                          timeout=CFG['timeout'], headers={'User-Agent':'ZoteroDualFetch/1.0'}) as r:
            if r.is_redirect:
                url = urljoin(url, r.headers['Location'])
                continue
            require(r.status_code == 200, 'http_'+str(r.status_code))
            buf = bytearray()
            for block in r.iter_content(65536):
                require(len(buf)+len(block) <= limit, 'too_large')
                buf.extend(block)
                if limit == LIMIT and len(buf)>=5:
                    require(buf.startswith(b'%PDF-'), 'not_pdf')
            return bytes(buf)
    raise ValueError('redirect_limit')

class Citation(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields = {}

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag=='meta' and d.get('name') and d.get('content'):
            self.fields[d['name'].lower()] = d['content'].strip()

def citation(url):
    parser = Citation()
    parser.feed(download(url,5000000).decode('utf8','replace'))
    return parser.fields

def api(url):
    return json.loads(download(url, 6000000))

def cached(url):
    path = ROOT/'metadata'/(hashlib.sha256(url.encode()).hexdigest()+'.json')
    if path.exists() and time.time()-path.stat().st_mtime < CFG['cache_hours']*3600:
        try:
            return json.loads(path.read_text('utf8'))
        except ValueError:
            pass
    data = api(url)['message']
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data),'utf8')
    return data

def reason(e):
    return str(e)[:100] if type(e) is ValueError else type(e).__name__
