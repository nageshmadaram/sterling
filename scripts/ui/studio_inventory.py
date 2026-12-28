#!/usr/bin/env python3
"""Reproducible candidate reachability ledger; static reachability is not authorization."""
import hashlib, json, re, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
SRC=ROOT/'frontend/src'
OUT=ROOT/'docs/design/studio'
EXCLUDED={'components/kite/ArchivedStrategiesPanel.tsx','components/kite/NavigatorEvidencePanel.tsx','components/kite/board/VectorBoard.tsx','components/kite/board/VectorSignalCard.tsx'}
ARCHIVE_IDS=['adaptive_edge','intraday','opening_volume_leaders','navigator','vector','journal','archived']
files={str(p.relative_to(SRC)):p for p in SRC.rglob('*') if p.suffix in {'.tsx','.ts'} and not any(x in p.parts for x in ['__tests__','test']) and not re.search(r'\.(test|spec)\.',p.name)}
edges={k:[] for k in files}; parents={k:[] for k in files}
for name,p in files.items():
 for target in re.findall(r'(?:from\s*|import\s*\(\s*|import\s*)[\'\"](\.[^\'\"]+)',p.read_text()):
  base=p.parent/target
  for candidate in [base,Path(str(base)+'.tsx'),Path(str(base)+'.ts'),base/'index.tsx',base/'index.ts']:
   try: key=str(candidate.resolve().relative_to(SRC.resolve()))
   except ValueError: continue
   if key in files:
    edges[name].append(key);parents[key].append(name);break
reachable=set(); pending=['main.tsx']
while pending:
 name=pending.pop()
 if name in reachable:continue
 reachable.add(name);pending.extend(edges.get(name,[]))
spec=(ROOT/'docs/design/Sterling-Studio-UI-Specification.md').read_text()
held=set(re.findall(r'`([^`]+\.tsx)`',spec.split('**Hold unless independently')[1].split('**Reading the schedule')[0]))
rows=[]
for name,p in sorted(files.items()):
 if p.suffix!='.tsx':continue
 excluded=name in EXCLUDED
 classification='EXCLUDED' if excluded else 'BLOCKED' if name in held or name not in reachable else 'NOT RUN'
 workspace='Echo' if '/radio/' in name else 'Space' if '/tv/' in name else 'ARC' if '/kite/' in name or '/charts/' in name else 'Shared'
 rows.append(dict(surface_id='owner:'+name,workspace=workspace,route={'Echo':'/radio','Space':'/tv','ARC':'/kite'}.get(workspace,'runtime-dependent'),component=p.stem,source_file='frontend/src/'+name,parent_component=sorted(parents[name]),feature_flag='existing runtime configuration; NOT RUN',permission_requirements='existing session/capability checks; NOT RUN',strategy_identity='runtime-dependent',archive_classification='excluded' if excluded else 'unverified' if name in held else 'candidate',static_reachable=name in reachable,desktop_status=classification,tablet_status=classification,mobile_status=classification,interaction_status=classification,accessibility_status=classification,visual_verification_status=classification,functional_verification_status=classification,outstanding_defects=[] if excluded else ['Runtime reachability, eligibility and state coverage not yet verified'],evidence_location='docs/design/studio/audit.json',source_sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
for line in spec.splitlines():
 m=re.match(r'\|([GASVE]\d{2})\s*([^|]*)\|',line)
 if m:
  sid=m[1]
  if any(r['surface_id']==sid for r in rows):continue
  rows.append(dict(surface_id=sid,workspace={'G':'Shared','A':'ARC','S':'ARC','V':'Space','E':'Echo'}[sid[0]],route={'G':'runtime-dependent','A':'/kite','S':'/kite','V':'/tv','E':'/radio'}[sid[0]],component=m[2].strip(),source_file='See specification §5 and owner records',parent_component=[],feature_flag='existing runtime configuration',permission_requirements='existing session, grant and capabilities',strategy_identity='account-specific' if sid[0]=='S' else None,archive_classification='candidate',**{k:'NOT RUN' for k in ['desktop_status','tablet_status','mobile_status','interaction_status','accessibility_status','visual_verification_status','functional_verification_status']},outstanding_defects=['Implementation and runtime verification outstanding'],evidence_location='docs/design/studio/audit.json'))
OUT.mkdir(parents=True,exist_ok=True)
(OUT/'implementation-ledger.json').write_text(json.dumps({'schema':1,'baseline':'0f097cd541d72ac340cee9fc380b96e62441b013','surfaces':rows},indent=2)+'\n')
archive_paths=[p for p in files if p in EXCLUDED or any(x in p.lower() for x in ['journal','navigator','vector','archivedstrateg'])]
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
changes=subprocess.check_output(['git','diff','--name-status','0f097cd541d72ac340cee9fc380b96e62441b013',head],cwd=ROOT,text=True).splitlines()
(OUT/'audit.json').write_text(json.dumps(dict(schema=1,head=head,baseline_changes=changes,graph_tools='BLOCKED: no graph MCP tools available; used relative static/dynamic import walk',candidate_owner_count=sum(p.suffix=='.tsx' for p in files.values()),reachable_owner_count=sum(k in reachable and p.suffix=='.tsx' for k,p in files.items()),archive_ids=ARCHIVE_IDS,archive_hashes={k:hashlib.sha256(files[k].read_bytes()).hexdigest() for k in archive_paths},eligibility='BLOCKED: account-specific enabled fixtures not supplied',live_execution='No production configuration changes or trading calls',scope='Static candidates include type-only imports and conditional branches; runtime coverage NOT RUN'),indent=2)+'\n')
print(json.dumps({'surfaces':len(rows),'candidate_owners':sum(p.suffix=='.tsx' for p in files.values()),'static_reachable_owners':sum(k in reachable and p.suffix=='.tsx' for k,p in files.items())}))
