"""Check that model excerpts are located in the supplied source blocks."""
import json
from pathlib import Path
from core import require

def check(a):
    obj=json.loads(Path(a.input).read_text(encoding='utf-8-sig'))
    require(obj.get('claims'),'empty claims')
    bad=[]
    for i,c in enumerate(obj['claims']):
        if not isinstance(c,dict) or not all(k in c for k in
                ('source_id','locator','excerpt','field','value','uncertain')):
            bad.append([i,'schema'])
            continue
        block=obj['blocks'].get(c['source_id'],{}).get(c['locator'],'')
        if not block or not c['excerpt'] or c['excerpt'] not in block:
            bad.append([i,'quote'])
        elif c['uncertain'] is not False or c['value'] is None:
            bad.append([i,'review'])
    return dict(total=len(obj['claims']),needs_review=bad,semantic_review_required=True)

