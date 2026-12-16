"""Opt-in, bounded recording of the existing PHP runner; no broker or order calls."""
from __future__ import annotations
import asyncio
from datetime import datetime
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import time
from zoneinfo import ZoneInfo
from app.engines.stepup import project_row
from app.engines.stepup.php_directional import DEFAULT_PROFILE
from app.services.stepup_tape import scope_digest

IST=ZoneInfo('Asia/Kolkata')
RESERVE=2*1024**3
LIMIT=64*1024**2
_last={}

def plan_for(runner, now):
    name=os.environ.get('STERLING_PHP_CAPTURE_PLAN')
    if not name:return None
    p=Path(name)
    if p.is_symlink() or p.stat().st_mode & 0o077:raise ValueError('private capture plan required')
    d=json.loads(p.read_text())
    if d.get('authorized') is not True or d.get('day')!=now.date().isoformat():return None
    if d.get('account_scope')!=scope_digest(runner.user_id,runner.account_id):return None
    if not '09:00:00'<=now.strftime('%H:%M:%S')<='15:45:00':return None
    root=Path(d['output'])
    card=Path('/run/media')/__import__('getpass').getuser()/'STERLING-CARD'
    if not card.is_mount() or root.resolve()!=root or not root.is_relative_to(card):raise ValueError('verified card output required')
    parent=root
    while not parent.exists():parent=parent.parent
    if parent.stat().st_dev!=card.stat().st_dev:raise ValueError('capture mount mismatch')
    return d

def snapshot(runner,now):
    from app.services.stepup_signals import _quote_key
    rows=[project_row(sym,runner.engine.get_state(sym),runner.quotes.get(_quote_key(sym),{}),data_source=runner.data_sources.get(sym)) for sym in runner.tokens]
    for row in rows:
        st=runner.engine.get_state(row['symbol']);row['last_observation_time']=st.last_ts if st else None
    return {'received_at':now.isoformat(),'session_date':runner.session_date,'backend_sha':os.environ.get('STERLING_RUNTIME_SHA'),
            'profile':DEFAULT_PROFILE,'quote_received_ms':runner.quote_received_ms,'process_id':os.getpid(),'live_execution':False,'rows':rows,
            'ticker_subscribed':runner.ticker_subscribed,'eligible':len(runner.tokens),'hydrated':len(runner.hydrated),
            'opening_observed':len(runner.live_open_seeded),'live_observed':len(runner.live_observed_symbols),
            'live_ticks_applied':runner.live_ticks_applied,'tape_dropped':runner.tick_tape.dropped_frames if runner.tick_tape else None,
            'queue_overflow':runner.tick_queue_overflow,'hydrate_error':runner.hydrate_error,
            'qualification':'Actual existing backend state; reference is never an engine input.'}

def write_frame(d,row):
    root=Path(d['output']);root.mkdir(parents=True,exist_ok=True,mode=0o700)
    path=root/'sterling.jsonl.gz'
    if path.is_symlink():raise ValueError('linked capture output refused')
    # Reserve room for the next bounded record before writing it.
    data=(json.dumps(row,allow_nan=False,separators=(',',':'))+'\n').encode()
    if len(data)>1024**2:raise ValueError('oversized capture frame')
    encoded=gzip.compress(data)
    if shutil.disk_usage(root).free < RESERVE+len(encoded)+4*1024**2:raise ValueError('capture reserve reached')
    if (path.stat().st_size if path.exists() else 0)+len(encoded)>LIMIT:raise ValueError('capture capacity reached')
    with path.open('ab') as f:f.write(encoded);f.flush()
    status={'last_frame':row['received_at'],'backend_sha':row['backend_sha'],'bytes':path.stat().st_size,'status':'RECORDING','plan_sha256':hashlib.sha256(json.dumps(d,sort_keys=True).encode()).hexdigest()}
    tmp=root/'status.tmp';tmp.write_text(json.dumps(status)+'\n');tmp.replace(root/'status.json')

async def record_runner(runner):
    now=datetime.now(IST);key=(runner.user_id,runner.account_id,now.date())
    if time.monotonic()-_last.get(key,-100)<15:return
    d=await asyncio.to_thread(plan_for,runner,now)
    if d is None:return
    _last[key]=time.monotonic()
    row=snapshot(runner,now)
    try:await asyncio.to_thread(write_frame,d,row)
    except Exception as exc:
        # A tiny failure receipt may use the protected reserve; never write more market data.
        try:
            p=Path(d['output'])/'status.json';p.write_text(json.dumps({'status':'FAILED','at':now.isoformat(),'error':str(exc)[:160]})+'\n')
        except OSError:pass
        raise
