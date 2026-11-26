from pathlib import Path
import sys,json,pandas as pd
repo=next(parent for parent in Path(__file__).resolve().parents if (parent/'backend/app').is_dir())
sys.path.insert(0,str(repo/'backend'))
from app.engines.backtest.unified_engine import _compute_metrics
from app.schemas.backtest import UnifiedBacktestRequest
rows=[]
for name,start,end,ending,want in [('same-day','2026-05-04','2026-05-04',1100,None),('reversed','2026-05-05','2026-05-04',1100,None),('exhausted','2025-05-04','2026-05-04',0,-100),('debt','2025-05-04','2026-05-04',-1,None),('calendar','2025-01-01','2026-01-01',1100,10.01)]:
 x=_compute_metrics([],1000,ending,start_dt=pd.Timestamp(start),end_dt=pd.Timestamp(end));assert x.cagr_pct==want,(name,x.cagr_pct,want);rows.append({'case':name,'cagr_pct':x.cagr_pct,'passed':True})
for val in [0,-1]:
 try:UnifiedBacktestRequest(strategy='supertrend',starting_capital=val)
 except ValueError:rows.append({'case':'invalid-initial-capital-'+str(val),'passed':True})
 else:raise AssertionError('invalid capital allowed')
Path('closure-boundaries.json').write_text(json.dumps({'source_commit':'933dc59be686e7873b78e3a5ecfdb8f32d0920ee','passed':len(rows),'results':rows},indent=2)+'\n');print('passed',len(rows))
