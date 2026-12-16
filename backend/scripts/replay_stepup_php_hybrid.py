"""Replay genuine ticker observations with unchanged PHP entries and two exit candidates.

No publisher inputs, option fills, inferred high/low path, P&L or claims of
out-of-sample improvement. This is a ticker-only replay, not the live runner's
hybrid candle/ticker reconstruction. Price receipt gaps remain unresolved.
"""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import subprocess
import json
from pathlib import Path
from zoneinfo import ZoneInfo
from app.engines.stepup.php_directional import create_php_engine, DEFAULT_PROFILE
from app.engines.stepup.engine import KITE_SYMBOL_MAP
from app.engines.stepup.hybrid_exit import HybridExitBook, LEGACY_EXIT_GEOMETRY


def replay(path, day):
    engine=create_php_engine()
    books={'php_exit_control':HybridExitBook(day,geometry='php'), 'maddy_style_v1_control':HybridExitBook(day,geometry=LEGACY_EXIT_GEOMETRY), 'maddy_style_candidate':HybridExitBook(day)}
    stats=Counter();seen=set();receipt={};first={};last={};entry_hash=hashlib.sha256();source_hash=hashlib.sha256()
    gap_counts=Counter();first_transitions={}
    limit=path.stat().st_size
    consumed=0
    with path.open('rb') as f:
        while consumed<limit:
            raw=f.readline(limit-consumed)
            consumed+=len(raw)
            if not raw:break
            source_hash.update(raw)
            if not raw.endswith(b'\n'):
                stats['partial_trailing_record']+=1
                break
            r=json.loads(raw)
            if r.get('kind')!='tick' or r.get('schema')!=3 or r.get('source')!='ticker':continue
            ts=r.get('ts_s');ms=r.get('received_ms');sym=r.get('sym');ident=r.get('observation_id')
            if (type(ts) is not int or type(ms) is not int or ms<ts*1000 or not ident
                or sym not in KITE_SYMBOL_MAP or not r.get('open')):
                stats['invalid_or_unsupported']+=1;continue
            stamp=datetime.fromtimestamp(ts,ZoneInfo('Asia/Kolkata'))
            if stamp.date().isoformat()!=day or stamp.strftime('%H:%M:%S')!=r.get('hms'):continue
            if not '09:15:00'<=r['hms']<'15:30:00' or r.get('post_close_feed'):continue
            if ident in seen:stats['duplicates']+=1;continue
            seen.add(ident)
            if ms<receipt.get(sym,-1):stats['out_of_order_symbol_receipts']+=1;continue
            if sym in receipt and ms-receipt[sym]>75_000:gap_counts[sym]+=1
            receipt[sym]=ms;first.setdefault(sym,r['hms']);last[sym]=r['hms']
            st=engine.get_state(sym);seed=st is None
            try:
                if seed:
                    st=engine.seed_from_open_bar(symbol=sym,session_date=day,session_open=r['open'],bar0_close=r['ltp'],ts=r['hms'])
                    events=[]
                    entry_hash.update(json.dumps([sym,'seed',st.direction,st.entry_index,str(st.entry_price),st.signal_time]).encode())
                else:
                    st,events,meta=engine.on_tick(symbol=sym,session_date=day,session_open=r['open'],ltp=r['ltp'],ts=r['hms'])
                if st is None or not st.active:stats['inactive']+=1;continue
                for e in events:
                    entry_hash.update(json.dumps([sym,e.kind,e.direction,e.entry_index,str(e.entry_price),e.ts]).encode())
                    stats['php_transitions']+=1
                    if sym not in first_transitions:
                        first_transitions[sym]={'time':e.ts,'kind':e.kind,'direction':e.direction,'entry':float(e.entry_price),'php_target':float(e.target_price)}
                evidence = 'ticker'
                if seed and (r['hms'] >= '09:15:05' or ms >= int(datetime.fromisoformat(day+'T09:15:05+05:30').timestamp()*1000)):
                    evidence = 'late_seed'
                    stats['late_opening_seeds']+=1
                for book in books.values():
                    book.observe(st,events,r['ltp'],r['hms'],seed=seed,evidence=evidence,exchange=KITE_SYMBOL_MAP[sym][0])
                stats['ticker_observations']+=1
            except ValueError:
                stats['invalid_state_or_clock']+=1
                for book in books.values():book.invalidate(sym,'REPLAY_INPUT_INVALID')
    assert len({b.counts['php_signals'] for b in books.values()})==1
    code_root=Path(__file__).resolve().parents[2]
    code_files=[Path(__file__),code_root/'backend/app/engines/stepup/hybrid_exit.py',code_root/'backend/app/engines/stepup/php_directional.py',code_root/'backend/app/engines/stepup/engine.py']
    code_digest=hashlib.sha256(b''.join(p.read_bytes() for p in code_files)).hexdigest()
    revision=subprocess.check_output(['git','-C',str(code_root),'rev-parse','HEAD'],text=True).strip()
    return {'implementation_sha256':code_digest,'code_revision':revision,'day':day,'entry_profile':DEFAULT_PROFILE,'entry_stream_sha256':entry_hash.hexdigest(),
        'source_sha256':source_hash.hexdigest(),'source_bytes_read':consumed,'source_bytes_at_start':limit,'stats':dict(stats),'first_ticker_by_symbol':first,'last_ticker_by_symbol':last,
        'observation_gaps_gt75s':dict(gap_counts),'first_php_transitions':first_transitions,
        'candidates':{name:book.snapshot(session_ended=True) for name,book in books.items()},
        'qualification':'Both exit candidates receive exactly the same PHP signal objects. Ticker-only replay starts each symbol at its first retained tick; late seeds and gaps are explicit. Underlying level observations, not trade fills, option economics, Maddy causal parity or out-of-sample evidence.'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--ticker',type=Path,required=True);p.add_argument('--day',required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();result=replay(a.ticker,a.day)
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({'stats':result['stats'],'candidates':{k:v['counts'] for k,v in result['candidates'].items()}}))
if __name__=='__main__':main()
