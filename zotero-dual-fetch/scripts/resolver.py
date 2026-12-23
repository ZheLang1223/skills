import re, html
from urllib.parse import quote, unquote, urlsplit
from common import citation, api, cached, norm, require

def clean(t):
    return ' '.join(html.unescape(re.sub('<[^>]+>','',t)).split())

def title(m):
    return clean(m['title'][0])

def resolve(query):
    q = query.strip()
    url = urlsplit(q) if q.startswith(('https://','http://')) else None
    text = unquote(url.path if url else q)
    match = re.search(r'10\.\d{4,9}/[^\s]+',text,re.I)
    if match:
        doi = match[0].removesuffix('.pdf')
    elif url:
        try:
            doi = citation(q)['citation_doi']
        except Exception:
            raise ValueError('need_doi_from_publisher_record')
        require(re.fullmatch(r'10\.\d{4,9}/\S+',doi),'invalid_doi')
    else:
        rows = api('https://api.crossref.org/works?rows=5&query.title='+quote(q))['message']['items']
        matches = {m['DOI'] for m in rows if m.get('title') and norm(title(m))==norm(q)}
        require(len(matches)==1,'need_unique_title_or_doi')
        doi = matches.pop()
    m = cached('https://api.crossref.org/works/'+quote(doi,safe='/'))
    require(m['DOI'].casefold()==doi.casefold() and title(m),'metadata_mismatch')
    return m

def record(m):
    kind = {'journal-article':'journalArticle','proceedings-article':'conferencePaper',
            'posted-content':'preprint','book-chapter':'bookSection'}.get(m['type'])
    require(kind,'unsupported_record_type')
    creators = []
    for a in m.get('author',[]):
        if a.get('family'):
            creators.append(dict(creatorType='author',firstName=a.get('given',''),lastName=a['family']))
        elif a.get('name'):
            creators.append(dict(creatorType='author',lastName=a['name'],fieldMode=1))
    r = dict(id=1,itemType=kind,title=title(m),DOI=m['DOI'],creators=creators,
             url='https://doi.org/'+m['DOI'],attachments=[],tags=[])
    container = {'conferencePaper':'proceedingsTitle','journalArticle':'publicationTitle',
                 'preprint':'repository','bookSection':'bookTitle'}[kind]
    if m.get('container-title'):
        r[container] = clean(m['container-title'][0])
    if m.get('published'):
        r['date'] = '-'.join(str(i).zfill(2) for i in m['published']['date-parts'][0])
    for key,field in [('page','pages'),('volume','volume'),('issue','issue'),
                      ('publisher','publisher'),('abstract','abstractNote'),('language','language')]:
        if m.get(key):
            r[field] = clean(m[key])
    if kind=='conferencePaper' and m.get('event',{}).get('name'):
        r['conferenceName'] = m['event']['name']
    return r
