"""Audit recorded PHP/reference displays at causal receipt clocks, without fitting an engine.

Publisher direction/rung is used ONLY for conditional geometry diagnostics.
It must never seed a replay or select a strategy profile. Inputs remain intact.
"""
from __future__ import annotations
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import gzip
import json
from pathlib import Path
import re
from app.engines.stepup.engine import parse_level_index
from app.engines.stepup.php_directional import DEFAULT_PROFILE, PROFILES

FIELDS = ('direction', 'entry', 'exit', 'stoploss')


def clock(value):
    dt = datetime.fromisoformat(value)
    if dt.utcoffset() is None:
        raise ValueError('Aware receipt clock required')
    return dt


def reference_geometry(row):
    cells = row['raw_cells']
    opening = Decimal(re.search(r'\bO\s*:\s*([\d.,]+)', cells[6]).group(1).replace(',', ''))
    levels = [parse_level_index(re.search(r'\((open|high\d+|low\d+)\)', cells[i], re.I).group(1)) for i in (3, 4)]
    return opening, *levels


def diagnose(local, reference, day, *, max_age_seconds=30):
    if max_age_seconds <= 0:
        raise ValueError('Positive maximum age required')
    a = sorted((x for x in local if x.get('session_date') == day and x['received_at'][:10] == day),
               key=lambda x: clock(x['received_at']))
    b = sorted((x for x in reference if x.get('response_received', '')[:10] == day and
                (x.get('complete') is True or x.get('layout_readable') is True)),
               key=lambda x: clock(x['response_received']))
    if not a or not b:
        raise ValueError('Both genuine session recordings required')
    times = [clock(x['received_at']) for x in a]
    seen = set(); counts = Counter(); profiles = {p: Counter() for p in (DEFAULT_PROFILE, 'extended_v4')}
    rung_values = defaultdict(dict); mismatches = {}; conditional_examples = []
    windows = Counter(); distinct_geometry = set(); previous = {}; reversals = Counter(); reversal_examples = []
    last_reference_clock = None
    for f in b:
        receipt = clock(f['response_received'])
        if not '09:15:00' <= receipt.strftime('%H:%M:%S') <= '15:30:00':
            continue
        if last_reference_clock is not None and (receipt-last_reference_clock).total_seconds() > 30:
            counts['reference_frame_gaps_gt_30s'] += 1
            previous.clear()
        last_reference_clock = receipt
        windows['regular_reference_frames'] += 1
        i = bisect_right(times, receipt)-1
        rows = {r['symbol']: r for r in a[i]['rows']} if i >= 0 and (receipt-times[i]).total_seconds() <= max_age_seconds else {}
        if not rows:
            windows['reference_frames_without_fresh_local'] += 1
        # Missing source rows break per-symbol transition continuity.
        for sym in set(previous)-set(f['rows']):
            previous.pop(sym, None)
        for sym, y in f['rows'].items():
            try:
                opening, entry_rung, target_rung = reference_geometry(y)
                typ = 'index' if sym in ('NIFTY', 'BANKNIFTY', 'SENSEX') else 'stock'
                for field, rung in (('entry', entry_rung), ('exit', target_rung)):
                    price = Decimal(str(y[field])); key = (sym, str(opening), rung)
                    rung_values[key].setdefault(str(price), {'receipt': f['response_received'], 'signal_time': y.get('signal_time'), 'field': field})
                    unique = (*key, str(price), field)
                    if unique not in distinct_geometry:
                        distinct_geometry.add(unique)
                        for profile, pc in profiles.items():
                            pc[field+'_observations'] += 1
                            try:
                                pred = opening if rung == 0 else (opening*(1+PROFILES[profile][typ][rung])).quantize(Decimal(1), rounding=ROUND_HALF_UP)
                                pc[field+'_matches'] += pred == price
                            except KeyError:
                                pc[field+'_unsupported'] += 1
                old = previous.get(sym)
                if old and old['direction'] != y['direction'] and old['entry'] == y['entry']:
                    status = ' '.join(y['raw_cells'][7].split())
                    match = re.fullmatch(r'(buy|sell)\s*/?\s*stoploss\s+at\s*([\d.]+)', status, re.I)
                    if match and match[1].upper() == old['direction']:
                        trigger, threshold = Decimal(match[2]), Decimal(str(old['stoploss']))
                        margin = threshold-trigger if old['direction'] == 'BUY' else trigger-threshold
                        label = 'same_rung_reversal_crossed_observed_stop' if margin >= 0 else 'same_rung_reversal_inconsistent_or_hidden_path'
                        reversals[label] += 1
                        if len(reversal_examples)<12:
                            reversal_examples.append({'symbol':sym,'receipt':f['response_received'],'trigger':str(trigger),'previous_stop':str(threshold),'classification':label})
                previous[sym] = y
                fingerprint = (sym, *(y.get(k) for k in FIELDS), y.get('signal_time'))
                if fingerprint in seen:
                    continue
                seen.add(fingerprint)
                x = rows.get(sym)
                if not x or not x.get('active') or Decimal(str(x.get('open'))) != opening:
                    counts['unpaired_changed_reference_rows'] += 1
                    continue
                counts['paired_changed_reference_rows'] += 1
                for k in FIELDS:
                    counts[k+'_matches'] += x.get(k) == y.get(k)
                same = (x['direction'] == y['direction'] and parse_level_index(x['entry_level']) == entry_rung)
                counts['same_direction_and_entry_rung'] += same
                if same:
                    for k in ('entry', 'exit', 'stoploss'):
                        counts['same_state_'+k+'_matches'] += x.get(k) == y.get(k)
                    if any(x.get(k) != y.get(k) for k in ('entry','exit','stoploss')) and len(conditional_examples)<12:
                        conditional_examples.append({'symbol':sym,'reference_receipt':f['response_received'],'local_receipt':a[i]['received_at'],
                            'entry_rung':entry_rung,'local':{k:x.get(k) for k in FIELDS},'reference':{k:y.get(k) for k in FIELDS}})
                elif sym not in mismatches:
                    mismatches[sym] = {'symbol':sym,'first_observed_mismatch':f['response_received'],'local_receipt':a[i]['received_at'],
                        'local':{k:x.get(k) for k in FIELDS+('entry_level','signal_time')},
                        'reference':{**{k:y.get(k) for k in FIELDS+('signal_time',)},'entry_level':entry_rung},
                        'qualification':'First observed mismatch, not first causal divergence; intervening transitions may be missing.'}
            except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError):
                counts['invalid_reference_geometry'] += 1
    changing = [{'symbol':k[0],'open':k[1],'rung':k[2],'observed_values':v} for k,v in sorted(rung_values.items()) if len(v)>1]
    return {'day':day,'scope':'Frozen publisher-comparator symbols actually present in recorded data; no strategy universe expansion',
        'receipt_alignment':'Latest local frame at or before reference receipt, maximum age '+str(max_age_seconds)+' seconds',
        'local_frames':len(a),'local_first':a[0]['received_at'],'local_last':a[-1]['received_at'],
        'reference_frames':len(b),'reference_first':b[0]['response_received'],'reference_last':b[-1]['response_received'],
        'counts':dict(counts),'windows':dict(windows),'conditional_geometry':{k:dict(v) for k,v in profiles.items()},
        'same_rung_changing_values':changing,'same_state_price_examples':conditional_examples,
        'first_observed_state_mismatches':list(mismatches.values()),'observed_stop_checks':dict(reversals),'stop_examples':reversal_examples,
        'qualification':'Conditional geometry is not causal replay, proprietary-formula recovery, profitability evidence or justification to select a fitted production profile.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--local',type=Path,required=True);p.add_argument('--reference',type=Path,action='append',required=True)
    p.add_argument('--day',required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    with gzip.open(args.local,'rt') as f:local=[json.loads(x) for x in f]
    reference=[]
    for path in args.reference:
        with path.open() as f:reference.extend(json.loads(x) for x in f)
    result=diagnose(local,reference,args.day)
    with args.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:result[k] for k in ('counts','windows','conditional_geometry','observed_stop_checks')}))

if __name__=='__main__':main()
