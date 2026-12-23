import re
from urllib.parse import quote
from core import remote,require,norm,date,failure,parallel

OA='https://api.openalex.org/'
BASE='type:article|review,is_paratext:false,is_retracted:false,primary_location.source.type:journal'

def identify(name,issn):
    if issn:
        require(re.fullmatch(r'\d{4}-\d{3}[\dXx]',issn),'expected ISSN e.g. 1530-437X')
        row,src=remote(OA+'sources/issn:'+issn.upper(),kind='profile')
    else:
        result,src=remote(OA+'sources',dict(search=name,per_page=25),'profile')
        rows=result['results']
        matches=[x for x in rows if norm(name) in {norm(x['display_name']),norm(x.get('abbreviated_title'))}]
        if len(matches)!=1:
            raise ValueError('use ISSN: '+str([(x['display_name'],x.get('issn_l')) for x in rows[:6]]))
        row=matches[0]
    require(row['type']=='journal','not_journal')
    return row,src

def doaj(issn):
    result,src=remote('https://doaj.org/api/search/journals/bibjson.pissn:'+issn+
                      '%20OR%20bibjson.eissn:'+issn,dict(pageSize=5),'policy')
    hits=[x['bibjson'] for x in result['results'] if issn in
          (x['bibjson'].get('pissn'),x['bibjson'].get('eissn'))]
    return dict(source=src,matches=len(hits),apc=hits[0].get('apc') if len(hits)==1 else None)

def profile(a):
    row,src=identify(a.journal,a.issn)
    year=int(date()[:4])
    counts={x['year']:x['works_count'] for x in row['counts_by_year']}
    out={k:row.get(k) for k in ('id','display_name','abbreviated_title','issn','issn_l',
         'host_organization_name','homepage_url','is_oa','is_in_doaj','apc_prices','apc_usd',
         'works_count','summary_stats')}
    out.update(source=src,yearly_all_works={y:counts.get(y) for y in range(year-5,year)},
               current_partial=counts.get(year),topics=[x['display_name'] for x in (row.get('topics') or [])[:10]])
    if row.get('issn_l') and not a.quick:
        try:
            out['doaj']=doaj(row['issn_l'])
        except Exception as exc:
            out['doaj']={'error':failure(exc)}
    return out

def crossref(issn,start,end,limit,topic):
    url='https://api.crossref.org/journals/'+issn+'/works'
    params={'filter':f'type:journal-article,from-pub-date:{start},until-pub-date:{end}',
            'rows':limit,'query.title':topic,'sort':'relevance' if topic else 'published','order':'desc'}
    data,src=remote(url,params)
    rows=[]
    for x in data['message']['items']:
        if x.get('update-to') or not x.get('title'):
            continue
        when=x.get('published',{}).get('date-parts',[[]])[0]
        rows.append(dict(title=x['title'][0],doi=x.get('DOI'),date='-'.join(map(str,when)),
            abstract=re.sub('<[^>]*>',' ',x.get('abstract') or ''),type='journal-article',
            author=next((y.get('family') for y in x.get('author',[]) if y.get('family')),None)))
    return dict(source=src,rows=rows)

def abstract(index):
    return ' '.join(word for _,word in sorted((n,w) for w,positions in (index or {}).items() for n in positions))

def paper(x):
    return dict(title=x.get('title') or '',doi=(x.get('doi') or '').removeprefix('https://doi.org/'),
        date=x.get('publication_date'),type=x.get('type'),id=x.get('id'),
        author=next((a['author']['display_name'] for a in x.get('authorships',[])),None),
        citations=x.get('cited_by_count'),abstract=abstract(x.get('abstract_inverted_index')),
        topic=(x.get('primary_topic') or {}).get('display_name'))

def works(sid,start,end,limit,topic=None,sample=False):
    params={'filter':f'{BASE},primary_location.source.id:{sid},from_publication_date:{start},to_publication_date:{end}',
            'per_page':limit,'search':topic}
    if sample:
        params.update(sample=limit,seed=1215)
    else:
        params['sort']='relevance_score:desc' if topic else 'publication_date:desc'
    data,src=remote(OA+'works',params)
    return dict(source=src,rows=[paper(x) for x in data['results']],total=data['meta']['count'])

