import argparse, json, os, time, hashlib
from pathlib import Path
from common import ROOT, require, reason, LIMIT
from resolver import resolve, title, record
from publishers.generic import route
from validator import check
from fetcher import fetch, ORDER
from zotero import Library

def parser():
    p = argparse.ArgumentParser()
    p.add_argument('paper')
    p.add_argument('--collection')
    p.add_argument('--commit',action='store_true')
    p.add_argument('--pdf',type=Path)
    p.add_argument('--version',choices=ORDER,default='unknown')
    p.add_argument('--allow',choices=ORDER,nargs='+',default=['published'])
    p.add_argument('--own-export',action='store_true')
    return p

def run(a,lib,out):
    require(not a.own_export or a.pdf,'missing_export')
    m = resolve(a.paper)
    pub,page,_ = route(m)
    out.update(doi=m['DOI'],title=title(m),publisher=pub,page=page,collection=a.collection)
    existing = lib.find(m)
    if existing:
        key = existing['key']
        out.update(item=key,attachment=lib.pdf(key,metadata=m))
        if a.collection:
            _,ck = lib.target(a.collection)
            out['in_collection'] = ck in existing.get('collections',[])
        return 'existing_pdf' if out['attachment'] else 'existing_pdf_unverified_or_missing'
    if a.commit:
        lib.target(a.collection)
        record(m)
    if a.pdf:
        path = a.pdf.resolve(strict=True)
        require(path.stat().st_size<=LIMIT,'too_large')
        if a.own_export:
            import tempfile
            directory = (Path(tempfile.gettempdir())/'browser-use'/'exports').resolve()
            require(path.parent==directory and path.suffix.lower()=='.pdf' and not a.pdf.is_symlink(),
                    'not_browser_export')
        data = path.read_bytes()
        info = check(data,m,a.version)
        require(info['version'] in a.allow,'version_not_allowed')
        out['source'] = 'file'
    else:
        result,errors = fetch(m,a.allow)
        out['attempt_errors'] = errors
        if not result:
            return 'browser_required'
        data,info = result
        out['source'] = 'api'
    out.update(info)
    if not a.commit:
        return 'dry_run'
    ROOT.mkdir(exist_ok=True,parents=True)
    lock = ROOT/(hashlib.sha256(m['DOI'].lower().encode()).hexdigest()+'.lock')
    with lock.open('x') as f:
        f.write(str(os.getpid()))
    try:
        out['attachment'] = lib.save(m,a.collection,data,info)
        out['item'] = lib.key
    finally:
        lock.unlink(missing_ok=True)
    if a.own_export:
        try:
            if path.read_bytes()==data:
                path.unlink()
                out['export_removed'] = True
            else:
                out['export_removed'] = False
        except OSError:
            out['export_removed'] = False
    return 'verified'

def main():
    start = time.monotonic()
    a = parser().parse_args()
    lib = Library()
    out = {}
    try:
        status = run(a,lib,out)
    except Exception as e:
        status = 'error' if lib.stage=='read' else 'write_unverified'
        out.update(stage=lib.stage,error=reason(e),item=lib.key or out.get('item'))
    out.update(status=status,seconds=round(time.monotonic()-start,2))
    print(json.dumps(out,ensure_ascii=False))
    return 0 if status in ('existing_pdf','verified','dry_run') else 2

if __name__=='__main__':
    raise SystemExit(main())
