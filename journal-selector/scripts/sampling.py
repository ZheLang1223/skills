import re
from collections import Counter
from datetime import date,timedelta
from core import period,parallel,require,digest,dump,HOME
from sources import works,crossref,identify,norm

NOISE=re.compile(r'^(?:(?:front|back|inside)\s+cover|cover (?:image|page)|table of contents|editorial\b|errat(?:um|a)\b|corrigendum\b|correction[: ]|retract(?:ion|ed)\b|masthead\b)',re.I)

def quarters(start,end):
    while start<=end:
        m=3*((start.month-1)//3)+4
        nxt=date(start.year+int(m>12),1 if m>12 else m,1)
        yield start,min(end,nxt-timedelta(days=1))
        start=nxt

def merge(groups,limit,details=False):
    papers={}
    subsets={}
    sources=[]
    errors=[]
    removed=Counter()
    for name,res in groups:
        if 'error' in res:
            errors.append([name,res['error']])
            continue
        sources.append(res['source'])
        ids=subsets.setdefault(name,[])
        for row in res['rows']:
            if len(ids)>=limit:
                break
            if not row['title'] or NOISE.search(row['title'].strip()):
                removed['non_body']+=1
                continue
            key=(row['doi'] or '').casefold() or digest(norm(row['title'])+norm(row.get('author'))+row['date'][:4])[:16]
            row['source_ref']=res['source'].get('ref')
            if key not in papers:
                papers[key]=row
            else:
                removed['overlap']+=1
                if not papers[key].get('abstract'):
                    papers[key]['abstract']=row.get('abstract')
                    papers[key]['abstract_source_ref']=row.get('source_ref')
            if key not in ids:
                ids.append(key)
    full=list(papers.values())
    for row in full:
        row['ref']=digest(str(row))
        dump(HOME/'papers'/(row['ref']+'.json'),row)
    return dict(samples=subsets,unique=len(full),with_abstract=sum(bool(x.get('abstract')) for x in full),
        types=Counter(x['type'] for x in full),topics=Counter(x['topic'] for x in full if x.get('topic')).most_common(10),
        filtered=removed,sources=sources,errors=errors,
        papers={k:{field:v for field,v in r.items() if details or field!='abstract'} for k,r in papers.items()})

def recent(a):
    start,end=period(a.years,a.until)
    require(1<=a.limit<=90,'limit 1..90')
    try:
        row,identity=identify(a.journal,a.issn)
    except Exception as exc:
        if not a.issn or 'not_journal' in str(exc):
            raise
        result=merge([('crossref',crossref(a.issn,start,end,a.limit,a.topic))],a.limit,a.details)
        result['warning']='OpenAlex unavailable; verify journal and Crossref coverage'
        return result
    sid=row['id'].split('/')[-1]
    jobs=[('latest',start,end,a.limit,None,False)]
    if a.topic:
        jobs.append(('relevant',start,end,a.limit,a.topic,False))
    if a.stratified:
        for lo,hi in quarters(start,end):
            jobs.append((str(lo),lo,hi,min(a.limit,6),None,True))
    results=parallel(lambda j:works(sid,*j[1:]),jobs)
    groups=list(zip([j[0] for j in jobs],results))
    if (a.crossref or not results[0].get('rows')) and row.get('issn_l'):
        groups.append(('crossref',parallel(lambda _:crossref(row['issn_l'],start,end,a.limit,a.topic),[0])[0]))
    out=merge(groups,a.limit,a.details)
    out.update(journal=row['display_name'],identity=identity,window=[str(start),str(end)])
    return out
