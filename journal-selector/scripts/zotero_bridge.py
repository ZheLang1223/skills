import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from core import settings,require

def rows(path):
    client=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    result=[]
    while True:
        url=f'http://127.0.0.1:23119/api/users/0/{path}?limit=100&start={len(result)}'
        with client.open(url,timeout=8) as r:
            batch=json.load(r)
            result.extend(x['data'] for x in batch)
            if not batch or len(result)>=int(r.headers.get('Total-Results',len(result))):
                return result

def collection(name):
    keys=[x['key'] for x in rows('collections') if x['name']==name]
    require(len(keys)==1,'collection_missing_or_ambiguous')
    items=rows('collections/'+keys[0]+'/items/top')
    return [{k:x.get(k) for k in ('key','title','publicationTitle','ISSN','DOI','date')}
            for x in items if x.get('itemType')=='journalArticle']

def skill_path():
    root=Path(settings().get('fetch_skill') or Path.home()/'.codex/skills/zotero-dual-fetch')
    require((root/'SKILL.md').is_file() and (root/'scripts/main.py').is_file(),'fetch_skill_unavailable')
    return root

def fetch(a):
    root=skill_path()
    papers=list(dict.fromkeys(a.doi if isinstance(a.doi,list) else [a.doi]))
    for doi in papers:
        require(re.fullmatch(r'10\.\d{4,9}/\S+',doi),'use_verified_doi')
    if not getattr(a,'direct',False):
        return dict(status='handoff_required',skill=str(root/'SKILL.md'),papers=papers,
                    collection=a.collection,commit=a.commit,allow=a.allow or ['published'],
                    executed=False)
    require(len(papers)==1,'direct_single_paper_only')
    cmd=[sys.executable,'-B','-X','utf8','scripts/main.py',papers[0]]
    if a.collection:
        cmd.extend(['--collection',a.collection])
    if a.commit:
        cmd.append('--commit')
    if a.allow:
        cmd.extend(['--allow',*a.allow])
    try:
        p=subprocess.run(cmd,cwd=root,capture_output=True,encoding='utf-8',timeout=240)
        obj=json.loads(p.stdout)
        require(obj['status'] in ('existing_pdf','verified','browser_required','dry_run',
            'existing_pdf_unverified_or_missing','write_unverified','error'),'unknown_tool_status')
        return obj
    except Exception as e:
        return dict(status='write_unverified' if a.commit else 'error',error=type(e).__name__)

