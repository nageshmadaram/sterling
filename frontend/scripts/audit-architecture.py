#!/usr/bin/env python3
"""Read-only tracked-artifact ledger. Never imports app code or reads runtime data.

Static declarations and candidate tests are navigation aids, not coverage,
permission proofs or evidence of broker/execution readiness.
"""
from __future__ import annotations
import argparse, ast, hashlib, json, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOMAINS = {
 'identity_access': ('auth', 'user', 'workspace', 'permission', 'administration', 'account_policy'),
 'market_data': ('candle', 'stream', 'histor', 'quote', 'market_data', 'instrument'),
 'signals_research': ('signal', 'supertrend', 'scanner', 'ema_', 'gamma', 'pcr', 'backtest', 'snapback'),
 'execution_safety': ('execution', 'risk', 'intent', 'safety', 'release_entry', 'order', 'kill', 'reconcil'),
 'portfolio_reporting': ('portfolio', 'position', 'holding', 'pnl', 'report', 'ledger'),
 'media': ('media', 'radio', 'tv', 'discovery', 'clay'),
 'operations_delivery': ('backup', 'release', 'deployment', 'doctor', 'health', 'todo', 'pull_request', 'sterling_stack'),
 'design_navigation': ('appearance', 'theme', 'stellar', 'workspace', 'glyph', 'icons8', 'navigation'),
}
def text_of(node):
 try: return ast.unparse(node)[:180]
 except Exception: return '<unresolved>'

def inspect_python(file: str, content: str) -> dict:
 tree=ast.parse(content,filename=file)
 imports=[];routes=[];symbols=[]
 for node in ast.walk(tree):
  if isinstance(node,ast.ImportFrom): imports.append(node.module or '')
  elif isinstance(node,ast.Import): imports.extend(a.name for a in node.names)
  if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
   symbols.append({'name':node.name,'line':node.lineno})
   for decorator in node.decorator_list:
    if not isinstance(decorator,ast.Call) or not isinstance(decorator.func,ast.Attribute):continue
    method=decorator.func.attr.lower()
    if method not in ('get','post','put','patch','delete','websocket','options','head','api_route'):continue
    path=decorator.args[0] if decorator.args else next((k.value for k in decorator.keywords if k.arg=='path'),None)
    dependencies=[text_of(d) for d in [*node.args.defaults,*node.args.kw_defaults] if d is not None and 'Depends(' in text_of(d)]
    methods=[method.upper()]
    if method=='api_route':
     field=next((k.value for k in decorator.keywords if k.arg=='methods'),None)
     methods=[x.value.upper() for x in field.elts if isinstance(x,ast.Constant) and isinstance(x.value,str)] if isinstance(field,(ast.List,ast.Tuple)) else ['GET'] if field is None else ['<unresolved>']
    for verb in methods: routes.append({'method':verb,'path':path.value if isinstance(path,ast.Constant) and isinstance(path.value,str) else text_of(path),'line':node.lineno,'function':node.name,'local_dependencies':dependencies})
 return {'imports':sorted(set(imports)),'symbols':symbols,'route_declarations':routes}

def build_ledger() -> dict:
 revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
 listing=subprocess.check_output(['git','ls-tree','-r','-l','-z',revision],cwd=ROOT).split(b'\0')
 records=[];errors=[]
 for raw in listing:
  if not raw:continue
  meta,path=raw.split(b'\t',1);file=path.decode();mode,kind,blob,size=meta.decode().split()
  if not (file.startswith(('frontend/','backend/','scripts/','deploy/','mobile/','.github/')) or file in ('Dockerfile','docker-compose.yml','.travis.yml','AGENTS.md')):continue
  if '/node_modules/' in file:continue
  tags=[domain for domain,terms in DOMAINS.items() if any(t in file.lower() for t in terms)]
  test='/tests/' in file or '/__tests__/' in file or '.test.' in file or '.spec.' in file
  record={'file':file,'git_blob':blob,'bytes':None if size=='-' else int(size),'mode':mode,'domains':tags,'kind':'test' if test else 'source_or_artifact','review':'static_inventory_only'}
  p=ROOT/file
  if file.endswith('.py') and file.startswith(('backend/app/','backend/tests/','scripts/')) and mode in ('100644','100755') and p.is_file() and p.resolve().is_relative_to(ROOT.resolve()):
   try:
    content=p.read_text(encoding='utf8');record.update(inspect_python(file,content));record.update(sha256=hashlib.sha256(content.encode()).hexdigest(),lines=len(content.splitlines()),parse='ok')
   except (SyntaxError,UnicodeError) as exc:errors.append({'file':file,'error':type(exc).__name__});record['parse']='error'
  records.append(record)
 domain_stats={domain:{'artifacts':sum(domain in r['domains'] for r in records),'candidate_tests_by_path':sum(domain in r['domains'] and r['kind']=='test' for r in records)} for domain in DOMAINS}
 return {'revision':revision,'scope':'Tracked application, tests, delivery and design artifacts. No runtime data/config credentials read. Python AST declarations; UI ledger generated separately. Path-tagged tests are candidates, not a coverage measurement. Missing files in a sparse checkout retain Git metadata only.','summary':{'artifacts':len(records),'python_files_parsed':sum(r.get('parse')=='ok' for r in records),'route_declarations':sum(len(r.get('route_declarations',[])) for r in records),'application_route_declarations':sum(len(r.get('route_declarations',[])) for r in records if r['file'].startswith('backend/app/')),'parse_errors':len(errors)},'domains':domain_stats,'errors':errors,'artifacts':records}

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
 report=build_ledger();args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps(report['summary']));return bool(report['errors'])
if __name__=='__main__':raise SystemExit(main())
