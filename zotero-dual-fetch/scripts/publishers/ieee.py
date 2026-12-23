import re

def number(url):
    m = re.search(r'(?:/document/|/abstract/document/|[?&]arnumber=)(\d+)',url)
    return m[1] if m else None

def route(meta):
    n = number(meta.get('resource',{}).get('primary',{}).get('URL',''))
    if not n:
        return None
    host = 'https://ieeexplore.ieee.org'
    return (host+'/document/'+n, [host+'/stampPDF/getPDF.jsp?tp=&arnumber='+n])
