import re
from collections import Counter
from core import parallel,period,require,norm
from sources import OA,BASE,remote
from zotero_bridge import collection

def combine(routes,refs):
    by_id={}
    for route,rows in routes.items():
        for rank,x in enumerate(rows,1):
            sid=x['key'].split('/')[-1]
            if not re.fullmatch(r'S\d+',sid):
                continue
            entry=by_id.setdefault(sid,dict(id=sid,journal=x['key_display_name'],hits={},ranks={}))
            entry['hits'][route]=x['count']
            entry['ranks'][route]=rank
    # Keep the first few of each route before filling the remaining space.
    for x in by_id.values():
        x['references']=refs.get(norm(x['journal']),0)
    def order(x):
        first=min(x['ranks'].values())
        # Reserve each route's leaders, then fuse overlapping ranks (retrieval only).
        fused=sum(1/(20+r) for r in x['ranks'].values())
        return (min(first,4),-fused,-x['references'],first,x['id'])
    return sorted(by_id.values(),key=order)

def discover(a):
    start,end=period(a.years,a.until)
    topics=list(dict.fromkeys(t.strip() for t in a.topic if t.strip()))
    require(topics or a.collection or a.doi,'provide --topic, --doi or --collection')
    require(1<=a.top<=250,'top 1..250')
    filt=f'{BASE},from_publication_date:{start},to_publication_date:{end}'
    def group(extra='',topic=None):
        data,src=remote(OA+'works',dict(filter=filt+extra,search=topic,group_by='primary_location.source.id',per_page=100))
        return dict(rows=data['group_by'],source=src)
    results=parallel(lambda t:group(topic=t),topics)
    routes={t:r['rows'] for t,r in zip(topics,results) if 'rows' in r}
    sources=[x['source'] for x in results if 'source' in x]
    errors=[x for x in results if 'error' in x]
    local=[]
    if a.collection:
        try:
            local=collection(a.collection)
        except Exception as exc:
            from core import failure
            errors.append(dict(task='library',error=failure(exc)))
    names=Counter(x['publicationTitle'] for x in local if x.get('publicationTitle'))
    refs=Counter()
    for name,n in names.items():
        refs[norm(name)]+=n
    def from_doi(doi):
        require(re.fullmatch(r'10\.\d{4,9}/[^|,\s]+',doi),'invalid DOI')
        from urllib.parse import quote
        x,src=remote(OA+'works/https://doi.org/'+quote(doi,safe='/'))
        journal=(x.get('primary_location') or {}).get('source') or {}
        require(journal.get('type')=='journal','non-journal DOI')
        return dict(key=journal['id'],key_display_name=journal['display_name'],count=1,source=src)
    seeds=parallel(from_doi,list(dict.fromkeys(a.doi)))
    seed_names=Counter()
    for x in seeds:
        if 'error' in x:
            errors.append(x)
        else:
            sources.append(x.pop('source'))
            seed_names[x['key_display_name']]+=1
            if seed_names[x['key_display_name']]==1:
                routes.setdefault('seed_doi',[]).append(x)
            else:
                for first in routes['seed_doi']:
                    if first['key']==x['key']:
                        first['count']+=1
    ranked=combine(routes,refs)
    selected=ranked[:a.top]
    totals={}
    ids=[x['id'] for x in selected]
    for batch in parallel(lambda block:group(',primary_location.source.id:'+'|'.join(block)),
                          [ids[i:i+40] for i in range(0,len(ids),40)]):
        if 'error' in batch:
            errors.append(batch)
        else:
            sources.append(batch['source'])
            totals.update({x['key'].split('/')[-1]:x['count'] for x in batch['rows']})
    for x in selected:
        total=totals.get(x['id'])
        x.update(window_total=total,high_volume=total/a.years>5000 if total else None,
                 fractions={q:round(n/total,6) if total and n<=total else None
                            for q,n in x['hits'].items() if q!='seed_doi'})
    return dict(window=[str(start),str(end)],candidate_count=len(ranked),candidates=selected,
                seed_journals=seed_names,local_journals=names,source_queries=sources,errors=errors)

