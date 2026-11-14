#!/usr/bin/env python3
"""Static endpoint inventory; does not certify runtime authentication.

Use backend/tests/unit/test_route_auth_coverage.py plus actual HTTP/WS negative
probes to certify access. This inventory covers explicit decorator declarations
without importing the trading backend or contacting any broker.
"""
from __future__ import annotations
import ast
import csv
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
TARGET=ROOT/'docs/security/2026-11-14-route-inventory.csv'
VERBS={'get':'GET','post':'POST','put':'PUT','patch':'PATCH','delete':'DELETE',
       'head':'HEAD','options':'OPTIONS','websocket':'WEBSOCKET'}

def literal(node):
    if isinstance(node,ast.Constant) and isinstance(node.value,str):return node.value
    return None

def list_methods(node):
    if isinstance(node,(ast.List,ast.Tuple,ast.Set)):
        return [literal(item) for item in node.elts if literal(item)]
    return []

def inventory():
    rows=[]
    for filename in sorted((ROOT/'backend/app/api/v1/endpoints').glob('*.py')):
        source=filename.read_text(encoding='utf-8');tree=ast.parse(source)
        prefixes={}
        for entry in tree.body:
            if not isinstance(entry,(ast.Assign,ast.AnnAssign)):continue
            value=entry.value
            if not isinstance(value,ast.Call) or not isinstance(value.func,ast.Name) or value.func.id!='APIRouter':continue
            keys=entry.targets if isinstance(entry,ast.Assign) else [entry.target]
            for target in keys:
                if isinstance(target,ast.Name):
                    prefixes[target.id]=next((literal(k.value) or '' for k in value.keywords if k.arg=='prefix'),'')
        for func in ast.walk(tree):
            if not isinstance(func,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
            # A source-code guard hint, not a runtime authorization proof.
            auth_names={'get_current_user','require_admin','require_global_admin','tma_user'}
            direct_names={n.id for n in ast.walk(func.args) if isinstance(n,ast.Name)}
            guard='direct-auth-reference' if direct_names.intersection(auth_names) else 'inspect-runtime'
            for decorator in func.decorator_list:
                if not isinstance(decorator,ast.Call) or not isinstance(decorator.func,ast.Attribute):continue
                method=decorator.func.attr
                if method not in VERBS and method not in ('api_route','websocket_route'):continue
                owner=decorator.func.value
                if not isinstance(owner,ast.Name) or not owner.id.endswith('router'):continue
                segment=literal(decorator.args[0]) if decorator.args else None
                if segment is None:continue
                methods=[VERBS[method]] if method in VERBS else (['WEBSOCKET'] if method=='websocket_route' else [])
                if method=='api_route':
                    for k in decorator.keywords:
                        if k.arg=='methods':methods=list_methods(k.value)
                if not methods:methods=['UNKNOWN']
                for verb in methods:
                    rows.append([str(filename.relative_to(ROOT)),func.lineno,verb,
                                 prefixes.get(owner.id,'')+segment,func.name,guard])
    return sorted(rows,key=lambda row:(row[0],row[2],row[3],row[1]))

if __name__=='__main__':
    rows=inventory(); TARGET.parent.mkdir(parents=True,exist_ok=True)
    # Every endpoint without a direct auth dependency must exactly match the
    # separately reviewed public-exception list. WebSockets have their own
    # first-frame identity verification; HEAD shares GET media cookie controls.
    check=ROOT/'backend/tests/unit/test_route_auth_coverage.py'
    tree=ast.parse(check.read_text(encoding='utf-8'))
    public=next(ast.literal_eval(n.value) for n in tree.body
        if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='PUBLIC' for t in n.targets))
    candidates={(method,path) for _,_,method,path,_,hint in rows
        if hint=='inspect-runtime' and method not in ('WEBSOCKET','HEAD')}
    if candidates!=set(public):
        raise SystemExit('Unreviewed anonymous candidate(s): '
             + repr(sorted(candidates-set(public)))
             + '; stale allow-list: '+repr(sorted(set(public)-candidates)))
    with TARGET.open('w',newline='',encoding='utf-8') as fp:
        writer=csv.writer(fp, lineterminator="\n")
        writer.writerow(['source_file','line','declared_method','declared_router_path','handler','static_dependency_hint'])
        writer.writerows(rows)
    print(f'{len(rows)} statically declared endpoint entries; not runtime certification')
