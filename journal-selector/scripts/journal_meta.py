import sys,json,argparse
from pathlib import Path
import extract,core,archive,sources,sampling,discover,zotero_bridge

def cli():
    p=argparse.ArgumentParser()
    subs=p.add_subparsers(dest='command',required=True)
    def cmd(name,fn):
        sub=subs.add_parser(name)
        sub.set_defaults(fn=fn)
        sub.add_argument('--refresh',action='store_true')
        return sub
    c=cmd('config',archive.config)
    for k in ('show','init'):
        c.add_argument('--'+k,action='store_true')
    for k in ('set-email','set-output-dir','set-fetch-skill'):
        c.add_argument('--'+k)
    c.add_argument('--min-items',type=int)
    c.add_argument('--min-chars',type=int)
    c.add_argument('--worker',choices=['auto','off'])
    pro=cmd('profile',sources.profile)
    pro.add_argument('--quick',action='store_true')
    r=cmd('recent',sampling.recent)
    for sub in (pro,r):
        group=sub.add_mutually_exclusive_group(required=True)
        group.add_argument('--journal')
        group.add_argument('--issn')
    for k in ('stratified','crossref','details'):
        r.add_argument('--'+k,action='store_true')
    r.add_argument('--topic')
    r.add_argument('--limit',type=int,default=20)
    d=cmd('discover',discover.discover)
    for sub,n in ((r,2),(d,3)):
        sub.add_argument('--years',type=int,default=n)
        sub.add_argument('--until')
    d.add_argument('--topic',action='append',default=[])
    d.add_argument('--doi',action='append',default=[])
    d.add_argument('--top',type=int,default=40)
    d.add_argument('--collection')
    cmd('library',lambda a:zotero_bridge.collection(a.collection)).add_argument('--collection',required=True)
    z=cmd('fetch',zotero_bridge.fetch)
    z.add_argument('--doi',required=True,action='append')
    z.add_argument('--direct',action='store_true',help='Explicit legacy single-paper CLI without host routing')
    z.add_argument('--collection')
    z.add_argument('--commit',action='store_true')
    z.add_argument('--allow',nargs='+',choices=['published','accepted','preprint'])
    cmd('check',extract.check).add_argument('--input',required=True)
    b=cmd('report',archive.report)
    b.add_argument('--input',required=True)
    b.add_argument('--output-dir')
    def get(a):
        import re
        core.require(re.fullmatch('[0-9a-f]{64}',a.ref),'invalid ref')
        return json.loads((core.HOME/'papers'/(a.ref+'.json')).read_text(encoding='utf-8'))
    cmd('paper',get).add_argument('--ref',required=True)
    return p

def main():
    if sys.platform=='win32':
        for stream in (sys.stdout,sys.stderr):
            stream.reconfigure(encoding='utf-8')
    a=cli().parse_args()
    core.REFRESH=a.refresh
    try:
        value=a.fn(a)
        print(json.dumps(value,ensure_ascii=False))
        if isinstance(value,dict) and (value.get('status') in ('handoff_required','error','write_unverified','browser_required','existing_pdf_unverified_or_missing')
           or (value.get('errors') and not (value.get('unique') or value.get('candidates') or value.get('local_journals')))):
            return 2
        return 0
    except Exception as e:
        print(json.dumps(dict(error=core.failure(e)),ensure_ascii=False))
        return 2

if __name__=='__main__':
    sys.exit(main())

