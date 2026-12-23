from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from urllib.parse import quote,urlsplit
from common import citation, CFG, api, download, reason
from validator import check
from publishers.generic import route

ORDER = ['published','accepted','preprint','unknown']

def locations(doi):
    work = api('https://api.openalex.org/works/https://doi.org/'+quote(doi,safe='/'))
    return [(x['pdf_url'],{'publishedVersion':'published','acceptedVersion':'accepted',
             'submittedVersion':'preprint'}.get(x.get('version'),'unknown'))
            for x in work.get('locations',[]) if x.get('pdf_url')]

def publisher(doi):
    fields = citation('https://doi.org/'+quote(doi,safe='/'))
    if fields.get('citation_doi','').lower()==doi.lower() and 'citation_pdf_url' in fields:
        return [(fields['citation_pdf_url'],'published')]
    return []

def semantic(doi):
    row = api('https://api.semanticscholar.org/graph/v1/paper/DOI:'+quote(doi,safe='/')+
              '?fields=openAccessPdf')
    x = row.get('openAccessPdf') or {}
    return [(x['url'],'unknown')] if x.get('url') else []

def fetch(m,allowed):
    errors = []
    pdf_lock = Lock()
    def attempt(pair):
        url, version = pair
        try:
            data = download(url)
            with pdf_lock:
                info = check(data,m,version)
            if info['version'] not in allowed:
                raise ValueError('version_'+info['version'])
            return data, info
        except Exception as e:
            errors.append([urlsplit(url).hostname,reason(e)])
    with ThreadPoolExecutor(CFG['workers']) as pool:
        sources = {'OpenAlex':locations,'Semantic Scholar':semantic,'publisher':publisher}
        tasks = {name:pool.submit(f,m['DOI']) for name,f in sources.items()}
        seen, jobs = set(), []
        def add(rows):
            for url,version in rows:
                if not url or url in seen or len(jobs)>=CFG['max_candidates']:
                    continue
                seen.add(url)
                if m['type']=='posted-content':
                    version = 'preprint'
                jobs.append(pool.submit(attempt,(url,version)))
        add([(u,'preprint' if m['type']=='posted-content' else 'published') for u in route(m)[2]])
        for name,job in tasks.items():
            try:
                add(job.result())
            except Exception as e:
                errors.append([name,reason(e)])
        good = [result for job in jobs if (result:=job.result())]
    return min(good,key=lambda x:ORDER.index(x[1]['version']),default=None),sorted(errors,key=str)
