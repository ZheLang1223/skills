import re, hashlib
import pymupdf
from common import norm, require, LIMIT
from resolver import title

def check(data,m,version):
    require(len(data)<=LIMIT and data.startswith(b'%PDF-'),'not_pdf')
    with pymupdf.open(stream=data,filetype='pdf') as doc:
        require(doc.page_count and not doc.needs_pass and not doc.is_repaired,'damaged_pdf')
        first = doc[0].get_text()
        text = norm(first)
        want = norm(title(m))
        doi = m['DOI'].lower()
        compact = re.sub(r'\s+','',first.lower())
        matched = re.search(re.escape(doi)+r'(?![0-9])',compact)
        names = [norm(a['family']) for a in m.get('author',[]) if a.get('family')]
        by_author = len(want)>=28 and any(len(n)>2 and n in text for n in names)
        require(want in text and (matched or by_author),'identity_uncertain')
        require(not re.search(r'^(supplementary (material|information)|supporting information)',
                              first.strip(),re.I),'supplement')
        if re.search(r'arxiv:|preprint|not peer.reviewed',first[:800],re.I):
            version = 'preprint'
        elif re.search(r'accepted (author )?manuscript|accepted for publication in',first[:1200],re.I):
            version = 'accepted'
        return dict(version=version,pages=len(doc),md5=hashlib.md5(data).hexdigest())
