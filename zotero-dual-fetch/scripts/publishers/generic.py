from urllib.parse import quote
from publishers import ieee

def route(meta):
    doi = meta['DOI']
    pdfs = [l['URL'] for l in meta.get('link',[]) if l.get('content-type')=='application/pdf']
    page = 'https://doi.org/'+quote(doi,safe='/')
    name = 'generic'
    if doi.lower().startswith('10.1109/'):
        name = 'ieee'
        result = ieee.route(meta)
        if result:
            page, extra = result
            pdfs += extra
    return name,page,pdfs
