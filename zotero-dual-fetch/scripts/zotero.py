import json, time, uuid, hashlib
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname
import requests
from common import require, norm, LIMIT
from resolver import record, title
from validator import check

class Library:
    def __init__(self):
        self.http = requests.Session()
        self.http.trust_env = False
        self.base = 'http://127.0.0.1:23119'
        self.stage = 'read'
        self.key = None

    def post(self,path,status=200,**kw):
        headers = kw.pop('headers',{})
        headers['X-Zotero-Connector-API-Version']='3'
        r = self.http.post(self.base+'/connector/'+path,headers=headers,timeout=40,
                           allow_redirects=False,**kw)
        require(r.status_code==status,path+'_http_'+str(r.status_code))
        return r

    def rows(self,path,**params):
        rows = []
        while True:
            r = self.http.get(self.base+'/api/users/0/'+path,timeout=12,allow_redirects=False,
                              params=dict(params,start=len(rows),limit=100))
            require(r.status_code==200,'local_api_'+str(r.status_code))
            page = r.json()
            rows.extend(x['data'] for x in page)
            if len(rows)>=int(r.headers.get('Total-Results',len(rows))) or not page:
                return rows

    def target(self,name):
        info = self.post('getSelectedCollection',json={}).json()
        require(info['libraryID']==1 and info['editable'] and info['filesEditable'],
                'select_writable_personal_library')
        tree = []
        for t in info['targets']:
            if t['level']==0 and t['id']!='L1':
                break
            tree.append(t)
        if not name:
            require(info['id'] is None,'specify_collection_or_select_library_root')
            return 'L1',None
        keys = [x['key'] for x in self.rows('collections') if x['name']==name]
        ids = [x['id'] for x in tree if x['name']==name and x['id'].startswith('C')]
        require(len(keys)==len(ids)==1,'collection_missing_or_ambiguous')
        return ids[0],keys[0]

    def find(self,m):
        doi = m['DOI'].casefold()
        rows = self.rows('items/top',q=m['DOI'],qmode='everything')
        hits = [x for x in rows if x.get('DOI','').strip().casefold()==doi]
        if not hits:
            rows = self.rows('items/top',q=title(m)[:45],qmode='titleCreatorYear')
            hits = [x for x in rows if norm(x.get('title',''))==norm(title(m))]
            require(not hits,'title_collision_check_existing')
        require(len(hits)<=1,'duplicate_doi')
        return hits[0] if hits else None

    def pdf(self,key,md5=None,metadata=None):
        for x in self.rows('items/'+key+'/children'):
            if x.get('parentItem')!=key or x.get('contentType')!='application/pdf':
                continue
            if md5 and (x.get('md5')!=md5 or x.get('linkMode') not in ('imported_url','imported_file')):
                continue
            r = self.http.get(self.base+'/api/users/0/items/'+x['key']+'/file',
                              allow_redirects=False,timeout=6)
            u = urlsplit(r.headers.get('Location',''))
            if u.scheme!='file' or u.netloc or u.path.startswith('//'):
                continue
            p = Path(url2pathname(u.path))
            if p.is_file() and p.stat().st_size<=LIMIT:
                data = p.read_bytes()
                if data.startswith(b'%PDF-') and hashlib.md5(data).hexdigest()==(md5 or x.get('md5')):
                    if metadata:
                        try:
                            check(data,metadata,'unknown')
                        except Exception:
                            continue
                    return x['key']

    def save(self,m,name,data,info):
        target,key = self.target(name)
        item = record(m)
        require(not self.find(m),'record_appeared_recheck')
        sid = uuid.uuid4().hex
        self.stage = 'saveItems'
        self.post('saveItems',201,json=dict(sessionID=sid,uri=item['url'],items=[item]))
        self.stage = 'updateSession'
        self.post('updateSession',json=dict(sessionID=sid,target=target,tags=[]))
        for _ in range(6):
            row = self.find(m)
            if row and set(row.get('collections',[]))==({key} if key else set()):
                break
            time.sleep(.4)
        else:
            raise ValueError('collection_readback_failed')
        self.key = row['key']
        require(norm(row['title'])==norm(item['title']),'title_readback_failed')
        self.stage = 'saveAttachment'
        meta = dict(sessionID=sid,parentItemID=1,url=item['url'],title='Full Text PDF')
        self.post('saveAttachment',201,data=data,headers={
            'X-Metadata':json.dumps(meta),'Content-Type':'application/pdf'})
        self.stage = 'verify'
        for _ in range(6):
            attachment = self.pdf(self.key,info['md5'])
            if attachment:
                return attachment
            time.sleep(.5)
        raise ValueError('attachment_readback_failed')
