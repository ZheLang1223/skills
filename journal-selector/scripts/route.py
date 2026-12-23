"""Skill-private routing state. No network or model calls."""
import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime,timezone
from pathlib import Path

from core import HOME,settings
CACHE = HOME/'runtime.json'
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,119}')
CHEAP = re.compile(r'\b(?:affordable|economical|inexpensive|low[- ]cost|budget[- ]friendly|cheapest)\b|低成本|经济型',re.I)

def route(model,status='ready'):
    if not isinstance(model,str) or not ID.fullmatch(model):
        raise ValueError('invalid_model_id')
    return dict(status=status,model=model,reasoning_effort='low',fork_turns='none')

def plan(count,chars):
    cfg=settings()
    if count<1 or chars<0:
        raise ValueError('invalid batch size')
    if cfg.get('worker')!='auto':
        return dict(status='local',reason='disabled')
    if count<cfg['min_items'] and chars<cfg['min_chars']:
        return dict(status='local',reason='small_batch')
    return get()

def get():
    try:
        obj=json.loads(CACHE.read_text(encoding='utf8'))
        expected=route(obj['model'])
        if all(obj.get(k)==v for k,v in expected.items()) and obj['last_verified']:
            return expected
    except (FileNotFoundError,ValueError,TypeError,KeyError):
        pass
    return dict(status='refresh')

def confirm(model):
    obj=route(model)
    obj['last_verified']=datetime.now(timezone.utc).isoformat()
    CACHE.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf8',dir=CACHE.parent,delete=False) as f:
        json.dump(obj,f,indent=2)
    os.replace(f.name,CACHE)
    return obj

def choose(rows,rejected=None):
    if rejected and get().get('model')==rejected:
        CACHE.unlink(missing_ok=True)
    for row in rows:
        name=row['id']
        desc=row['description']
        if name==rejected or 'low' not in row['efforts']:
            continue
        if re.search(r'\b(legacy|deprecated|retired|not affordable)\b',desc,re.I):
            continue
        if CHEAP.search(desc):
            return route(name,'candidate')
    return dict(status='local',reason='no_economical_model')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='action',required=True)
    gate=sub.add_parser('plan')
    gate.add_argument('--items',required=True,type=int)
    gate.add_argument('--chars',type=int,default=0)
    sub.add_parser('choose').add_argument('--rejected')
    sub.add_parser('confirm').add_argument('model')
    a=parser.parse_args()
    if a.action=='choose':
        result=choose(json.load(sys.stdin),a.rejected)
    elif a.action=='confirm':
        result=confirm(a.model)
    else:
        result=plan(a.items,a.chars)
    print(json.dumps(result))
