import json,re,os
from pathlib import Path
from core import settings,CONFIG,require,dump,write,date,digest

def config(a):
    cfg=settings()
    if a.set_output_dir:
        p=Path(a.set_output_dir).expanduser()
        require(p.is_absolute(),'absolute path required')
        p.mkdir(parents=True,exist_ok=True)
        cfg['default_output_dir']=str(p.resolve())
    if a.set_email:
        require(re.fullmatch(r'[^\s@]+@[^\s@]+',a.set_email),'invalid email')
        cfg['polite_email']=a.set_email
    for k in ('min_items','min_chars'):
        value=getattr(a,k,None)
        if value is not None:
            require(value>0,'positive threshold required')
            cfg[k]=value
    if a.worker:
        cfg['worker']=a.worker
    if a.set_fetch_skill:
        p=Path(a.set_fetch_skill).resolve()
        require(p.name=='zotero-dual-fetch' and (p/'scripts/main.py').is_file(),'invalid skill')
        cfg['fetch_skill']=str(p)
    if a.init or any((a.set_output_dir,a.set_email,a.worker,a.set_fetch_skill,a.min_items,a.min_chars)):
        dump(CONFIG,cfg)
    return dict(cfg,polite_email=bool(cfg['polite_email']),configured=bool(cfg['default_output_dir']),
                key_available=bool(os.getenv('OPENALEX_API_KEY')),config=str(CONFIG))

def slug(x):
    require(isinstance(x,str) and re.fullmatch(r'[\w-]{1,100}',x),'unsafe or missing identifier')
    return x

def render(obj):
    kind=obj['kind']
    require(kind in ('journal','assessment','comparison','discovery','manuscript','preflight','plan'),'kind')
    title=obj['title']
    require(title.strip() and '\n' not in title,'title')
    sources=obj.get('sources',{})
    lines=['# '+title,'']
    for heading,claims in obj['sections'].items():
        lines.extend(['## '+heading,''])
        for claim in claims:
            refs=claim.get('refs',[])
            require(all(r in sources for r in refs),'missing source ID')
            label=claim.get('type','事实')
            require(label in ('事实','判断','待核验','建议','用户条件'),'claim type')
            if not refs and label in ('事实','判断'):
                label='待核验'
            lines.append('- **'+label+'** '+claim['text']+' '+''.join('[^'+r+']' for r in refs))
        lines.append('')
    for k,s in sources.items():
        slug(k)
        require(s.get('location') and s.get('checked'),'missing locator/date')
        lines.append(f"[^{k}]: {s['location']} · {s['checked']}")
    meta=dict(kind=kind,updated=date())
    if kind=='journal':
        allowed={'journal','issn_l','issn','publisher','jcr','cas','ccf','oa','fees','risk','evidence','level'}
        require(set(obj.get('fields',{}))<=allowed,'keep study fields out of journal profile')
        meta.update(obj.get('fields',{}))
    else:
        meta.update(study=slug(obj['study']),revision=slug(obj['revision']))
    return '---\n'+''.join(k+': '+json.dumps(v,ensure_ascii=False)+'\n' for k,v in meta.items())+'---\n\n'+'\n'.join(lines)+'\n'

def report(a):
    root=Path(require(a.output_dir or settings()['default_output_dir'],'choose_output_directory')).expanduser().resolve()
    o=json.loads(Path(a.input).read_text(encoding='utf-8-sig'))
    body=render(o)
    kind=o['kind']
    if kind=='journal':
        rel=Path('journals')/(slug(o['journal_id'])+'.md')
    elif kind in ('comparison','discovery'):
        rel=Path('comparisons' if kind=='comparison' else 'discoveries')/(date()+'-'+o['study']+'-'+o['revision']+'.md')
    else:
        prefix=kind+('-'+slug(o['journal_id']) if kind in ('assessment','preflight') else '')
        rel=Path('studies')/o['study']/o['revision']/(prefix+'.md')
    path=root/rel
    require(path.resolve().is_relative_to(root),'outside_output')
    for name in o.get('links',[]):
        target=root/'journals'/(slug(name)+'.md')
        require(target.is_file() and target.resolve().is_relative_to(root),'missing journal link')
        body+='\n['+name+']('+Path(os.path.relpath(target,path.parent)).as_posix()+')\n'
    marker='\n<!-- journal-selector:end '
    require(marker not in body,'invalid marker')
    tail='\n\n## 个人笔记\n'
    mode='new'
    if path.exists():
        old=path.read_text(encoding='utf-8')
        before,sep,after=old.partition(marker)
        check,close,notes=after.partition(' -->')
        if sep and close and digest(before)==check and (kind=='journal' or before==body):
            tail=notes
            mode='updated'
        else:
            path=path.with_suffix('.pending-'+digest(body)[:12]+'.md')
            mode='merge_required'
            require(not path.exists(),'pending file exists')
    write(path,body+marker+digest(body)+' -->'+tail)
    return dict(status=mode,path=str(path))

