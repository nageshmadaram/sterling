"""Verify rung refresh/latched-price evidence from genuine saved publisher responses.

No publisher data enters the strategy. A synchronized initialization-style
cohort is observable; a server restart or its internal cause is NOT inferred.
"""
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import argparse
import gzip
import hashlib
import json
import re
from scripts.capture_stepup_reference import parse
from scripts.diagnose_stepup_php_prices import reference_geometry, clock
from app.engines.stepup.hybrid_exit import EXIT_GEOMETRIES, LEGACY_EXIT_GEOMETRY, EXIT_GEOMETRY


def status(row):
    return ' '.join(row['raw_cells'][7].split())


def initialization(row):
    text = status(row).lower()
    return ('target' not in text and 'stoploss' not in text
            and re.match(r'^(?:bought|sold|buy|sell)\s+at\b',text) is not None)


def audit(sources, day, *, verify_raw=False):
    frames=[]
    for path in sources:
        with path.open() as f:
            frames.extend((json.loads(x),path.parent) for x in f)
    frames.sort(key=lambda v:clock(v[0]['response_received']))
    previous={};previous_receipts={};previous_frame_symbols=set();opening_values=defaultdict(set);initial_rows=None;events=[];counts=Counter();cohorts=defaultdict(list);raw_verified=set();examples=[]
    for f,folder in frames:
        stamp=clock(f['response_received'])
        if stamp.date().isoformat()!=day or not '09:15:00'<=stamp.strftime('%H:%M:%S')<='15:30:00':continue
        if not (f.get('complete') or f.get('layout_readable')):continue
        if initial_rows is None:
            initial_rows=list(f['rows'].values())
        if verify_raw:
            key=(str(folder),f['content_sha256'])
            if key not in raw_verified:
                raw=gzip.open(folder/'raw'/(f['content_sha256']+'.html.gz'),'rb').read()
                if hashlib.sha256(raw).hexdigest()!=f['content_sha256']:raise ValueError('Raw response hash mismatch')
                parsed=parse(raw.decode('utf-8',errors='replace'))
                if parsed['rows']!=f['rows']:raise ValueError('Parsed rows differ from retained raw HTML')
                raw_verified.add(key)
        for sym,row in f.get('rows',{}).items():
            try:
                opening,entry_rung,target_rung=reference_geometry(row)
                opening_values[sym].add(str(opening))
                old=previous.get(sym)
                adjacent = (sym in previous_frame_symbols and sym in previous_receipts
                            and (stamp-previous_receipts[sym]).total_seconds()<=30)
                previous[sym]=row
                previous_receipts[sym]=stamp
                core=(row['direction'],row['entry'],row['exit'],row['stoploss'],row['signal_time'],status(row))
                if old is not None:
                    old_core=(old['direction'],old['entry'],old['exit'],old['stoploss'],old['signal_time'],status(old))
                    numeric=(row['entry'],row['exit'])!=(old['entry'],old['exit'])
                    if numeric:
                        counts['numeric_entry_or_exit_changes']+=1
                        if row['signal_time']==old['signal_time']:counts['price_changes_without_signal_clock_change']+=1
                    elif row['ltp']!=old['ltp']:
                        counts['ltp_changes_without_entry_or_exit_repricing']+=1
                    if not numeric and row['raw_cells'][6]!=old['raw_cells'][6]:
                        counts['ohl_changes_without_entry_or_exit_repricing']+=1
                    if row['signal_time']<old['signal_time']:counts['signal_clock_regressions']+=1
                    if core==old_core:continue
                event={'symbol':sym,'receipt':f['response_received'],'signal_time':row['signal_time'],
                    'open':str(opening),'direction':row['direction'],'entry_rung':entry_rung,'target_rung':target_rung,
                    'entry':row['entry'],'exit':row['exit'],'stoploss':row['stoploss'],'status':status(row),
                    'initialization_style':initialization(row),'previous_observed':old is not None,
                    'frame_present_count':len(f['rows']),'frame_complete':f.get('complete') is True}
                events.append(event)
                if old is not None and initialization(row):cohorts[row['signal_time']].append(event)
                if old is not None and adjacent and row['direction']!=old['direction'] and 'stoploss' in status(row).lower():
                    counts['reversal_changes']+=1
                    counts['reversals_retaining_entry_price']+=row['entry']==old['entry']
                if old is not None and adjacent and row['direction']==old['direction'] and 'target' in status(row).lower():
                    counts['target_changes']+=1
                    counts['target_changes_promoting_previous_target_to_entry']+=row['entry']==old['exit']
            except (KeyError,ValueError,AttributeError,ArithmeticError):
                if verify_raw:raise
                counts['unreadable_rows']+=1
        previous_frame_symbols=set(f['rows'])
    synchronized=[]
    for stamp,rows in sorted(cohorts.items()):
        by_symbol={r['symbol']:r for r in rows}
        if (len(by_symbol)>1 and any(r['frame_complete'] for r in rows)
                and len(by_symbol)>=max(r['frame_present_count'] for r in rows)/2):
            synchronized.append({'signal_time':stamp,'symbols':sorted(by_symbol),'count':len(by_symbol),
                'first_receipt':min(r['receipt'] for r in rows),'examples':list(by_symbol.values())[:3],
                'qualification':'Synchronized initialization-style display refresh; internal restart/configuration cause unknown.'})
    anchor=synchronized[0]['signal_time'] if synchronized else None
    geometry={name:Counter() for name in (LEGACY_EXIT_GEOMETRY,EXIT_GEOMETRY)}
    mismatches={name:[] for name in geometry};seen=set();constraints=defaultdict(list)
    # Conditioning is on the observed post-refresh label, not the response
    # clock. Old latched signals can coexist with refreshed signals.
    for e in events:
        if anchor is None or e['signal_time']<anchor:continue
        kind='index' if e['symbol'] in ('NIFTY','BANKNIFTY','SENSEX') else 'stock'
        rung=e['target_rung'];opening=Decimal(e['open']);actual=Decimal(str(e['exit']))
        key=(e['symbol'],e['open'],rung,str(actual))
        if key in seen:continue
        seen.add(key)
        if rung:constraints[(kind,rung)].append((actual,opening,e['symbol']))
        for name,counts_for_profile in geometry.items():
            counts_for_profile['distinct_targets']+=1
            factor=EXIT_GEOMETRIES[name][kind].get(rung)
            predicted=opening if rung==0 else ((opening*(1+factor)).quantize(Decimal(1),rounding=ROUND_HALF_UP) if factor is not None else None)
            counts_for_profile['matches']+=actual==predicted
            counts_for_profile['non_open_targets']+=rung!=0
            counts_for_profile['non_open_matches']+=rung!=0 and actual==predicted
            if predicted is None:counts_for_profile['unsupported']+=1
            if predicted!=actual:mismatches[name].append({**e,'predicted':str(predicted) if predicted is not None else None})
    all_geometry={name:Counter() for name in geometry}; resolved=[]; regressions=[]; all_seen=set()
    for e in events:
        key=(e['symbol'],e['open'],e['target_rung'],str(e['exit']))
        if key in all_seen:continue
        all_seen.add(key)
        kind='index' if e['symbol'] in ('NIFTY','BANKNIFTY','SENSEX') else 'stock'
        rung=e['target_rung'];opening=Decimal(e['open']);actual=Decimal(str(e['exit']));matches={}
        for name in all_geometry:
            factor=EXIT_GEOMETRIES[name][kind].get(rung)
            predicted=opening if rung==0 else ((opening*(1+factor)).quantize(Decimal(1),rounding=ROUND_HALF_UP) if factor is not None else None)
            matches[name]=predicted==actual
            all_geometry[name]['distinct_targets']+=1
            all_geometry[name]['matches']+=predicted==actual
            all_geometry[name]['non_open_targets']+=rung!=0
            all_geometry[name]['non_open_matches']+=rung!=0 and predicted==actual
        if matches[EXIT_GEOMETRY] and not matches[LEGACY_EXIT_GEOMETRY]:resolved.append(e)
        if matches[LEGACY_EXIT_GEOMETRY] and not matches[EXIT_GEOMETRY]:regressions.append(e)
    ranges=[]
    for (kind,rung),v in sorted(constraints.items()):
        lower=max((px-Decimal('.5'))/opening-1 for px,opening,sym in v)
        upper=min((px+Decimal('.5'))/opening-1 for px,opening,sym in v)
        ranges.append({'instrument_type':kind,'rung':rung,'lower_inclusive':str(lower),'upper_exclusive':str(upper),
            'nonempty':lower<upper,'instruments':sorted({sym for px,opening,sym in v}),
            'qualification':'Rounding constraints bound a coefficient; they do not uniquely recover a formula.'})
    initial_constraints=defaultdict(list)
    for row in initial_rows or []:
        opening,entry_rung,target_rung=reference_geometry(row)
        kind='index' if row['symbol'] in ('NIFTY','BANKNIFTY','SENSEX') else 'stock'
        for rung,field in ((entry_rung,'entry'),(target_rung,'exit')):
            if rung:initial_constraints[(kind,rung)].append((Decimal(str(row[field])),opening,row['symbol']))
    initial_ranges=[]
    for (kind,rung),v in sorted(initial_constraints.items()):
        lower=max((px-Decimal('.5'))/opening-1 for px,opening,sym in v)
        upper=min((px+Decimal('.5'))/opening-1 for px,opening,sym in v)
        initial_ranges.append({'instrument_type':kind,'rung':rung,'lower_inclusive':str(lower),
            'upper_exclusive':str(upper),'nonempty':lower<upper,'instruments':sorted({sym for px,opening,sym in v})})
    return {'day':day,'counts':dict(counts),'opening_price_changes':{s:sorted(v) for s,v in opening_values.items() if len(v)>1},'raw_responses_verified':len(raw_verified),'synchronized_refreshes':synchronized,
        'post_refresh_anchor':anchor,'conditional_exit_geometry':{k:dict(v) for k,v in geometry.items()},
        'remaining_target_mismatches':mismatches,'initial_snapshot_rounding_constraints':initial_ranges,
        'all_regular_conditional_exit_geometry':{k:dict(v) for k,v in all_geometry.items()},
        'resolved_target_examples':resolved,'regressed_target_examples':regressions,'rounding_constraints':ranges,'events':events,
        'qualification':'Observed state/refresh relationship only. No server-restart claim, live reference-driven parameter switching, causal parity or profitability proof. Morning/gap limitations remain.'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=Path,action='append',required=True);p.add_argument('--day',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--verify-raw',action='store_true')
    a=p.parse_args();r=audit(a.reference,a.day,verify_raw=a.verify_raw)
    with a.output.open('x') as f:json.dump(r,f,indent=2);f.write('\n')
    print(json.dumps({k:r[k] for k in ('counts','raw_responses_verified','post_refresh_anchor','conditional_exit_geometry')}))
if __name__=='__main__':main()
