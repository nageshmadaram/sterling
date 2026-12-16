"""Compare genuine recorded final displays. No source labels enter either engine."""
import argparse,gzip,json,re
from decimal import Decimal
from datetime import datetime,time
from zoneinfo import ZoneInfo
from pathlib import Path

def compare(sterling,reference,day,allow_partial_reference=False):
    local=[];remote=[]
    with gzip.open(sterling,'rt') as f:
        for line in f:
            r=json.loads(line)
            if r.get('session_date')==day and r.get('received_at','')[:10]==day:local.append(r)
    with reference.open() as f:
        for line in f:
            r=json.loads(line)
            if (r.get('complete') is True or (allow_partial_reference and r.get('layout_readable') is True)) and r.get('response_received','')[:10]==day:remote.append(r)
    if not local or not remote:raise ValueError('both genuine session recordings required')
    a=local[-1];b=remote[-1]
    local_clock=datetime.fromisoformat(a['received_at']);remote_clock=datetime.fromisoformat(b['response_received'])
    if local_clock.utcoffset() is None or remote_clock.utcoffset() is None:raise ValueError('aware capture clocks required')
    final_window=(local_clock.astimezone(ZoneInfo('Asia/Kolkata')).time()>=time(15,30)
                  and remote_clock.astimezone(ZoneInfo('Asia/Kolkata')).time()>=time(16,20))
    aa={r['symbol']:r for r in a['rows']};bb={s:dict(r) for s,r in b['rows'].items()}
    for r in bb.values():
        cells=r.get('raw_cells',[])
        if len(cells)==8:
            match=re.search(r'\bO\s*:\s*([\d,.]+)',cells[6],re.I)
            if match:r['open']=float(match.group(1).replace(',',''))
            for index,name in [(3,'entry_level'),(4,'exit_level')]:
                match=re.search(r'\((open|high\d+|low\d+)\)',cells[index],re.I)
                if match:r[name]=match.group(1).lower()
    fields=('direction','entry','exit','stoploss')
    rows=[]
    for sym in sorted(set(aa)|set(bb)):
        x=aa.get(sym);y=bb.get(sym)
        rows.append({'symbol':sym,'sterling':{k:x.get(k) for k in fields+('entry_level','exit_level','signal_time','last_observation_time')} if x else None,
                     'reference':{k:y.get(k) for k in fields+('entry_level','exit_level','signal_time')} if y else None,
                     'opening_match':bool(x and y and x.get('open') is not None and y.get('open') is not None and Decimal(str(x['open']))==Decimal(str(y['open']))),
                     'matches':{k:x.get(k)==y.get(k) for k in fields} if x and y else {},
                     'active':x.get('active',False) if x else False})
    common=[r for r in rows if r['sterling'] and r['reference'] and r['active'] and r['opening_match']]
    return {'day':day,'kind':'final recorded end-of-day displays','sterling_receipt':a['received_at'],'reference_receipt':b['response_received'],'reference_page_update_times':b.get('page_update_times',[]),
            'backend_sha':a['backend_sha'],'backend_shas':sorted({r['backend_sha'] for r in local if r.get('backend_sha') is not None}),'process_ids':sorted({r.get('process_id',0) for r in local}),'profile':a['profile'],'local_frames':len(local),'complete_reference_frames':sum(r.get('complete') is True for r in remote),'accepted_reference_frames':len(remote),'reference_complete':b.get('complete'),'reference_missing':b.get('missing',[]),'reference_duplicates':b.get('duplicates',[]),'reference_rejected':b.get('rejected',[]),
            'final_window_observed':final_window,'opening_observed':a.get('opening_observed'),'eligible':a.get('eligible'),'queue_overflow':a.get('queue_overflow'),'tape_dropped':a.get('tape_dropped'),'common_active':len(common),'field_matches':{k:sum(r['matches'].get(k,False) for r in common) for k in fields},
            'all_fields_match':sum(all(r['matches'].values()) for r in common),'rows':rows,
            'qualification':'Final display comparison only. Different observation clocks, missing opening/ticks and publisher post-close changes require separate audit; not proof of intraday causal parity or profitability.'}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--allow-partial-reference',action='store_true');p.add_argument('--sterling',type=Path,required=True);p.add_argument('--reference',type=Path,required=True);p.add_argument('--day',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=compare(a.sterling,a.reference,a.day,a.allow_partial_reference);a.output.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
