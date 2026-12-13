import React,{useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {useKiteStatus} from '../../../hooks/useKite';
import {useIsSimulation} from '../../../store/useViewStore';
import {api} from '../../../utils/api';
import type {StepUpHistoryResponse,StepUpHistoricalWatch} from '../../../hooks/useStepUp';
import './StepUpQualifiedPane.css';
import {StepUpQualificationAudit,type AuditRow} from './StepUpQualificationAudit';

type Row={rank?:number;sector_rank?:number;highlighted?:boolean;observation_id:string;mode:'unified'|'sectoral';key:string;symbol:string;sector:string|null;watch_side:'CE'|'PE';ltp:number;entry:number;stop:number;target:number;reward_risk:number;qualified_at:string;received_at:string;actionable:false;outcome:'NOT_TRACKED'};
type LifecycleEvent={id:string;kind:string;receipt_ms:number;signal_id:[string,number];reason?:string;contract?:{key:string;side:string;lot_size:number};premium_proxy?:number;trade?:{contract:string;side:string;net:number;buy_price_proxy:number;sell_price_proxy:number;exit_reason:string}};
type History={adopted_history?:{events:LifecycleEvent[];reason:string|null;capacity_reached:boolean};audit?:AuditRow[];audit_capacity_reached?:boolean;session_date:string;rows:Row[];reason:string|null;live_execution:false;research_only:true;active_state_restorable:false;capacity_reached:boolean};
const dateIst=(offset=0)=>new Date(Date.now()+330*60000+offset*86400000).toISOString().slice(0,10);
const px=(v:number)=>Number.isFinite(v)?v.toFixed(2):'—';
export function StepUpObservedHistory({day,mode}:{day:string;mode:'unified'|'sectoral'}){
  const broker=useKiteStatus();
  const sim=useIsSimulation();
  const account=(broker.data as {account_id?:string|null}|undefined)?.account_id??'';
  const enabled=!sim&&!!account&&day>=dateIst(-89)&&day<=dateIst();
  const q=useQuery<History>({queryKey:['stepup-observed-history',account,day],
    queryFn:({signal})=>api.get<History>('/api/v1/stepup/next-observed-history?'+new URLSearchParams({account_id:account,session_date:day}),{signal}),
    enabled,retry:false,refetchInterval:day===dateIst()?30000:false,gcTime:0});
  const result=enabled&&!q.isError&&q.data?.session_date===day&&q.data.research_only===true&&q.data.live_execution===false&&q.data.active_state_restorable===false?q.data:undefined;
  const [showDetails,setShowDetails]=useState(false);
  const rows=(result?.rows??[]).filter(r=>r.mode===mode&&r.actionable===false&&r.outcome==='NOT_TRACKED').sort((a,b)=>b.qualified_at.localeCompare(a.qualified_at)||(a.rank??Infinity)-(b.rank??Infinity)||a.key.localeCompare(b.key));
  if(mode==='sectoral') {
  return <div className="stepup-signal-content">
    <p className="stepup-next-message">{day===dateIst()?'Today':day} · Recorded observations, not actual broker fills. Retention: up to 90 days.</p>
    {!enabled?<p role="status">Select an account and valid session.</p>:q.isError?<p role="status">Recorded history unavailable.</p>:q.isFetching&&!result?<p role="status">Loading recorded qualifications…</p>:null}
    {result?.capacity_reached&&<p role="status">History storage cap reached; later observations may be absent.</p>}
    {result?.reason&&result.reason!=='NO_RECORDED_QUALIFICATIONS'&&result.reason!=='NO_RECORDED_EVIDENCE'&&<p role="status">{result.reason}</p>}
    <div className="stepup-audit-heading"><strong>Recorded underlying qualifications</strong><span className="stepup-sub">{result?.rows.length||result?.audit?.length?rows.length:'—'} · rank at observation</span></div>
    <div className="stepup-qualified-grid">{rows.map(r=><article className={"stepup-qualified-card"+(r.highlighted?" stepup-ranked-highlight":"")} key={r.observation_id}>
      <div className="stepup-qualified-head"><div><strong>{r.rank!=null&&<span className="stepup-rank">#{r.rank} </span>}{r.symbol}</strong><span className="stepup-sub">{r.key} · {r.sector??'Unclassified'}</span></div><strong className="stepup-watch-side" data-side={r.watch_side}>{r.watch_side} · Historical</strong></div>
      <div className="stepup-qualified-levels"><span>Observed underlying <strong>{px(r.ltp)}</strong></span><span>R/R <strong>{px(r.reward_risk)}</strong></span></div>
      <div className="stepup-qualified-levels"><span>Stop <strong>{px(r.stop)}</strong></span><span>Entry <strong>{px(r.entry)}</strong></span><span>Target <strong>{px(r.target)}</strong></span></div>
      <div className="stepup-qualified-detail">Recorded at {r.qualified_at.slice(11,19)} IST · Outcome not tracked</div>
    </article>)}</div>
    {result&&!rows.length&&<p className="stepup-empty">{result.audit?.length?"No qualified observations recorded for this mode; see stage audit below.":"Historical evidence unavailable for this session. No zero-signal conclusion can be made."}</p>}
    <StepUpQualificationAudit key={day+mode} rows={result?.audit?.length?result.audit:undefined} mode={mode} historical capacity={result?.audit_capacity_reached}/>
  </div>;
  }
  return <div className="stepup-signal-content">
    {!enabled?<p role="status">Select an account and valid session.</p>:q.isError?<p role="status">History unavailable.</p>:q.isFetching&&!result?<p role="status">Loading signals…</p>:null}
    {result&&<HistorySignals key={account+':'+day+':'+mode} day={day} account={account} mode={mode} result={result} rows={rows} connected={broker.data?.connected===true}/>}
    {result&&<details key={account+day} className="stepup-watch-details" onToggle={e=>setShowDetails(e.currentTarget.open)}>
      <summary>Data details</summary>
      {showDetails&&<>
      <p className="stepup-sub">Recorded observations are not broker fills. Retention: up to 90 days.</p>
      {result.capacity_reached&&<p role="status">History storage cap reached; records may be incomplete.</p>}
      {result.adopted_history?.capacity_reached&&<p role="status">Option archive capacity reached.</p>}
      {result.reason&&<p className="stepup-sub">{result.reason}</p>}
      {mode==='unified'&&result.adopted_history?.reason&&<p className="stepup-sub">{result.adopted_history.reason}</p>}
      <StepUpQualificationAudit key={day+mode} rows={result.audit?.length?result.audit:undefined} mode={mode} historical capacity={result.audit_capacity_reached}/>
      {mode==='unified'&&day<dateIst()&&!rows.length&&<LegacyRecords key={day+account} day={day} account={account}/>}
      </>}
    </details>}
  </div>;
}


type RangeDay={day:string;qualified_count:number|null;audit_count:number;adopted_entries:number|null;capacity_reached:boolean;reason:string|null};
type RangeResponse={from_date:string;to_date:string;offset:number;mode:string;days:RangeDay[];total_days:number;next_offset:number|null;reason:string|null;live_execution:false};
export function StepUpObservedRange({from,to,mode}:{from:string;to:string;mode:'unified'|'sectoral'}){
  const broker=useKiteStatus(),sim=useIsSimulation();
  const account=(broker.data as {account_id?:string|null}|undefined)?.account_id??'';
  const [offset,setOffset]=useState(0);
  const [selected,setSelected]=useState('');
  const enabled=!sim&&!!account&&from>=dateIst(-89)&&from<=to&&to<=dateIst();
  const q=useQuery<RangeResponse>({queryKey:['stepup-history-range',account,from,to,mode,offset],
    queryFn:({signal})=>api.get<RangeResponse>('/api/v1/stepup/next-observed-history-range?'+new URLSearchParams({account_id:account,from_date:from,to_date:to,mode,offset:String(offset)}),{signal}),
    enabled,retry:false,gcTime:0,refetchInterval:to===dateIst()?30000:false});
  const result=enabled&&!q.isError&&q.data?.from_date===from&&q.data.to_date===to&&q.data.mode===mode&&q.data.offset===offset&&q.data.live_execution===false?q.data:undefined;
  return <div className="stepup-signal-content">
    <p className="stepup-sub">{from===dateIst()?'Today':from} – {to===dateIst()?'Today':to} · Select a session to view its signals.</p>
    {!enabled?<p role="status">Select a real account and valid range.</p>:q.isError?<p role="status">Range history unavailable.</p>:q.isFetching&&!result?<p role="status">Loading sessions…</p>:null}
    {result?.reason&&<p role="status">{result.reason}</p>}
    {result?.days.map(d=><div key={d.day} className="stepup-range-session">
      <button type="button" className="stepup-btn stepup-range-row" aria-expanded={selected===d.day} onClick={()=>setSelected(selected===d.day?'':d.day)}>
        <strong>{d.day===dateIst()?'Today':d.day}</strong><span>{d.qualified_count===null?'Qualification evidence unavailable':d.qualified_count+' recorded qualifications'}</span>
        {mode==='unified'&&<span>{d.adopted_entries===null?'Option history unavailable':d.adopted_entries+' recorded entries'}</span>}
        {d.capacity_reached&&<span>Partial archive</span>}
      </button>
      {selected===d.day&&<StepUpObservedHistory day={d.day} mode={mode}/>}
    </div>)}
    {result&&result.total_days>7&&<div className="stepup-signal-toolbar">
      <button type="button" className="stepup-btn" disabled={!offset} onClick={()=>{setSelected('');setOffset(Math.max(0,offset-7));}}>Newer</button>
      <span>{offset+1}–{Math.min(offset+7,result.total_days)} of {result.total_days} days</span>
      <button type="button" className="stepup-btn" disabled={result.next_offset===null} onClick={()=>{setSelected('');if(result.next_offset!==null)setOffset(result.next_offset);}}>Older</button>
    </div>}
  </div>;
}


type LegacyRow={signal_id:string;symbol:string;qualified_at:string;watch_side:'CE'|'PE';ltp:number;entry:number;stop:number;target:number};
type LegacyResponse={session_date:string;rows:LegacyRow[];reason:string|null;partial:boolean;source:string;unified_qualified:false;live_execution:false};
function LegacyRecords({day,account}:{day:string;account:string}){
  const [open,setOpen]=useState(false);
  const q=useQuery<LegacyResponse>({queryKey:['stepup-retained-legacy-records',account,day],
    queryFn:({signal})=>api.get<LegacyResponse>('/api/v1/stepup/next-legacy-records?'+new URLSearchParams({account_id:account,session_date:day}),{signal}),
    enabled:open,retry:false,gcTime:0,refetchOnWindowFocus:false});
  const result=open&&!q.isError&&q.data?.session_date===day&&q.data.source==='legacy_original_ticker_qualification'&&q.data.unified_qualified===false&&q.data.live_execution===false?q.data:undefined;
  return <section className="stepup-signal-content">
    <button type="button" className="stepup-btn" aria-expanded={open} onClick={()=>setOpen(!open)}>{open?'Hide':'Inspect'} retained original StepUp signals</button>
    {open&&<><p className="stepup-next-message">Older original-source ticker records only. Historical Unified market/sector qualification and adopted option logic are not established for these records.</p>
      {q.isError?<p role="status">Original tape unavailable.</p>:q.isFetching&&!result?<p role="status">Checking retained tape…</p>:null}
      {result?.reason&&<p role="status">{result.reason}</p>}
      {result?.partial&&<p role="status">Bounded inspection; additional records may exist.</p>}
      {result?.rows.map(r=><article className="stepup-qualified-card" key={r.signal_id}><div className="stepup-qualified-head"><strong>{r.symbol}</strong><span>{r.watch_side} · Original source</span></div>
        <div className="stepup-qualified-levels"><span>Entry <strong>{px(r.entry)}</strong></span><span>Stop <strong>{px(r.stop)}</strong></span><span>Target <strong>{px(r.target)}</strong></span></div>
        <div className="stepup-qualified-detail">{r.qualified_at.slice(11,19)} IST · Underlying only</div>
      </article>)}</>}
  </section>;
}

// Explicit historical research fallback. Never publish into observed or adopted archives.
const minuteOutcomes:Record<string,string>={STOP_CLOSE_PROXY:'Stop at minute close',TARGET_CLOSE_PROXY:'Target at minute close',SESSION_END_CLOSE_PROXY:'Neither level observed at close',PENDING:'Outcome pending'};
function validMinuteRow(row:StepUpHistoricalWatch,day:string){
  return row.status==='HISTORICAL'&&row.evidence_kind==='MINUTE_CLOSE_PROXY'&&row.replayed===true&&row.data_eligible===false&&
    (row.watch_side==='CE'||row.watch_side==='PE')&&typeof row.signal_id==='string'&&row.signal_id.startsWith(day+':')&&
    typeof row.qualified_at==='string'&&row.qualified_at.startsWith(day+'T')&&
    [row.ltp,row.entry,row.stop,row.target].every(v=>typeof v==='number'&&Number.isFinite(v)&&v>0);
}
type DisplaySignal={id:string;symbol:string;side:'CE'|'PE'|null;time:string;ltp?:number|null;entry?:number|null;stop?:number|null;target?:number|null;outcome:string;detail?:string;contract?:string};
type HistorySource='options'|'qualified'|'replay';
const sourceLabels:Record<HistorySource,string>={options:'Unified modeled option entries',qualified:'Qualified underlying',replay:'Original StepUp replay · underlying'};
const pageSize=10;
const displayPrice=(v:number|null|undefined)=>typeof v==='number'?px(v):'—';
function uniqueSignals(rows:DisplaySignal[]){
  const seen=new Set<string>();
  return rows.filter(r=>{if(seen.has(r.id))return false;seen.add(r.id);return true;});
}
function HistorySignals({day,account,mode,result,rows,connected}:{day:string;account:string;mode:'unified'|'sectoral';result:History;rows:Row[];connected:boolean}){
  const [layout,setLayout]=useState<'list'|'cards'>('list');
  const [chosen,setChosen]=useState<HistorySource|null>(null);
  const [search,setSearch]=useState('');
  const [side,setSide]=useState<'ALL'|'CE'|'PE'>('ALL');
  const [page,setPage]=useState(0);
  const events=mode==='unified'?(result.adopted_history?.events??[]):[];
  const opens=events.filter(e=>e.kind==='PAPER_OPEN');
  const replayAvailable=mode==='unified'&&day<dateIst();
  const defaultSource:HistorySource=opens.length?'options':rows.length?'qualified':replayAvailable?'replay':'qualified';
  const source=chosen==='options'&&!opens.length?defaultSource:chosen??defaultSource;
  const q=useQuery<StepUpHistoryResponse>({queryKey:['stepup-unified-minute-recovery',account,day],
    queryFn:({signal})=>api.get<StepUpHistoryResponse>('/api/v1/stepup/signals?'+new URLSearchParams({account_id:account,history_date:day}),{signal}),
    enabled:source==='replay'&&replayAvailable&&connected,retry:false,staleTime:5*60_000,gcTime:5*60_000,refetchOnWindowFocus:false,refetchOnReconnect:false});
  const response=!q.isError&&q.data?.session_date===day?q.data:undefined;
  const data=response?.next_strategy;
  const valid=data?.research_only===true&&data.live_execution===false&&data.option_economics_verified===false&&data.profitability_verified===false?data:undefined;
  const candidates=valid?.minute_proxy_signals??[];
  const replayRows=candidates.filter(r=>validMinuteRow(r,day)).sort((a,b)=>b.qualified_at.localeCompare(a.qualified_at));
  const closed=new Map(events.filter(e=>e.kind==='PAPER_CLOSED').map(e=>[JSON.stringify(e.signal_id),e]));
  const unresolved=new Map(events.filter(e=>e.kind==='PAPER_UNRESOLVED').map(e=>[JSON.stringify(e.signal_id),e]));
  const optionRows:DisplaySignal[]=[...opens].sort((a,b)=>b.receipt_ms-a.receipt_ms).map(e=>{
    const exit=closed.get(JSON.stringify(e.signal_id)),contract=e.contract?.key??exit?.trade?.contract;
    const direction=e.contract?.side??exit?.trade?.side;
    return {id:JSON.stringify(e.signal_id),symbol:e.signal_id[0],contract,side:direction==='CE'||direction==='PE'?direction:null,time:new Date(e.receipt_ms).toLocaleTimeString('en-GB',{timeZone:'Asia/Kolkata'}),entry:e.premium_proxy??exit?.trade?.buy_price_proxy,outcome:exit?.trade?.exit_reason??(unresolved.has(JSON.stringify(e.signal_id))?'Unresolved — no observed exit':'Entry observed (modeled)'),detail:exit?.trade?'Modeled exit '+px(exit.trade.sell_price_proxy)+' · Net ₹'+px(exit.trade.net):unresolved.get(JSON.stringify(e.signal_id))?.reason};
  });
  const qualifiedRows:DisplaySignal[]=rows.map(r=>({id:r.observation_id,symbol:r.symbol,contract:r.key,side:r.watch_side,time:r.qualified_at.slice(11,19),ltp:r.ltp,entry:r.entry,stop:r.stop,target:r.target,outcome:'Not tracked',detail:(r.rank!=null?'Rank #'+r.rank+' · ':'')+'R/R '+px(r.reward_risk)}));
  const reconstructed:DisplaySignal[]=replayRows.map(r=>({id:r.signal_id!,symbol:r.symbol,side:r.watch_side,time:r.qualified_at.slice(11,19),ltp:r.ltp,entry:r.entry,stop:r.stop,target:r.target,outcome:minuteOutcomes[r.outcome??'']??'Unavailable',detail:r.outcome_at?r.outcome_at.slice(11,19)+' IST':undefined}));
  const all=uniqueSignals(source==='options'?optionRows:source==='qualified'?qualifiedRows:reconstructed);
  const filtered=all.filter(r=>(side==='ALL'||side===r.side)&&(r.symbol+' '+(r.contract??'')).toUpperCase().includes(search.trim().toUpperCase()));
  const last=Math.max(0,Math.ceil(filtered.length/pageSize)-1), current=Math.min(page,last);
  const visible=filtered.slice(current*pageSize,(current+1)*pageSize);
  const sources:HistorySource[]=[...(opens.length?['options' as const]:[]),'qualified',...(replayAvailable?['replay' as const]:[])];
  const status=source==='replay'?(q.isFetching&&!valid?'Loading signals…':q.isError?'History request failed.':!connected&&!valid?'Connect Kite to load history.':response&&!valid?'History unavailable.':!valid?'Loading signals…':null):null;
  return <section aria-label="Historical signals" className="stepup-signal-content">
    <div className="stepup-signal-toolbar">
      <strong>{source==='replay'&&(!valid||(!all.length&&(valid.minute_proxy_symbols!==42||candidates.length>0||Object.keys(valid.minute_proxy_errors??{}).length>0)))?'Signals —':source==='qualified'&&!rows.length&&!result.audit?.length?'Signals —':all.length+' signals'}</strong>
      {sources.length>1?<select className="stepup-input" aria-label="Signal source" value={source} onChange={e=>{setChosen(e.target.value as HistorySource);setPage(0);}}>{sources.map(v=><option key={v} value={v}>{sourceLabels[v]}</option>)}</select>:<span className="stepup-sub">{sourceLabels[source]}</span>}
      <button type="button" className="stepup-btn" aria-label={layout==='list'?'Switch to card view':'Switch to list view'} title={layout==='list'?'Card view':'List view'} onClick={()=>setLayout(layout==='list'?'cards':'list')}>
        <svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5">{layout==='list'?<><rect x="1.5" y="1.5" width="5" height="5" rx="1"/><rect x="9.5" y="1.5" width="5" height="5" rx="1"/><rect x="1.5" y="9.5" width="5" height="5" rx="1"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/></>:<><path d="M1 3h14M1 8h14M1 13h14"/></>}</svg>
      </button>
    </div>
    <div className="stepup-controls">
      <input className="stepup-input" type="search" aria-label="Search historical signals" placeholder="Search symbol" value={search} onChange={e=>{setSearch(e.target.value);setPage(0);}}/>
      {(['ALL','CE','PE'] as const).map(v=><button type="button" key={v} className="stepup-btn" aria-pressed={side===v} onClick={()=>{setSide(v);setPage(0);}}>{v}</button>)}
    </div>
    {(result.capacity_reached||(source==='options'&&result.adopted_history?.capacity_reached))&&<span className="stepup-sub">Partial archive</span>}
    {status&&<p role="status">{status}</p>}
    {source==='replay'&&q.isError&&<button type="button" className="stepup-btn" disabled={q.isFetching||!connected} onClick={()=>void q.refetch()}>Retry</button>}
    {source==='replay'&&valid&&<span className="stepup-sub">{valid.minute_proxy_symbols??'—'}/42 covered · Not Unified-qualified{Object.keys(valid.minute_proxy_errors??{}).length?' · Partial data':''}{replayRows.length!==candidates.length?' · Invalid records excluded':''}</span>}
    {source==='qualified'&&!rows.length&&<p className="stepup-empty">No recorded qualifications available.</p>}
    {source==='replay'&&valid&&!all.length&&<p className="stepup-empty">{valid.minute_proxy_symbols===42&&candidates.length===0&&!Object.keys(valid.minute_proxy_errors??{}).length?'No replay signals.':'Signal evidence incomplete.'}</p>}
    {all.length>0&&!filtered.length&&<p className="stepup-empty">No matching signals.</p>}
    {visible.length>0&&(layout==='list'?<div className="stepup-table-wrap"><table className="stepup-table" aria-label="Historical signal list">
      <thead><tr><th>Symbol</th><th>LTP</th><th>Signal</th><th>Entry</th><th>Target</th><th>SL</th><th>Outcome</th></tr></thead>
      <tbody>{visible.map(r=><tr key={r.id}><td><strong>{r.symbol}</strong>{r.contract&&<span className="stepup-sub">{r.contract}</span>}</td><td>{displayPrice(r.ltp)}</td><td className="stepup-watch-side" data-side={r.side??undefined}>{r.side??'—'}<span className="stepup-sub">{r.time}</span></td><td>{displayPrice(r.entry)}</td><td>{displayPrice(r.target)}</td><td>{displayPrice(r.stop)}</td><td>{r.outcome}{r.detail&&<span className="stepup-sub">{r.detail}</span>}</td></tr>)}</tbody>
    </table></div>:<div className="stepup-qualified-grid" aria-label="Historical signal cards">{visible.map(r=><article className="stepup-qualified-card" key={r.id}>
      <details><summary><strong>{r.symbol}</strong> · <strong className="stepup-watch-side" data-side={r.side??undefined}>{r.side??'—'}</strong> · {displayPrice(r.ltp??r.entry)}<span className="stepup-sub">{r.contract? r.contract+' · ':''}{r.time} IST · {r.outcome}</span></summary>
      <div className="stepup-qualified-levels"><span>SL <strong>{displayPrice(r.stop)}</strong></span><span>Entry <strong>{displayPrice(r.entry)}</strong></span><span>Target <strong>{displayPrice(r.target)}</strong></span></div>
      {r.detail&&<div className="stepup-qualified-detail">{r.detail}</div>}</details>
    </article>)}</div>)}
    {filtered.length>0&&<div className="stepup-signal-toolbar"><button type="button" className="stepup-btn" disabled={current===0} onClick={()=>setPage(current-1)}>Previous</button><span>{current*pageSize+1}–{Math.min(filtered.length,(current+1)*pageSize)} of {filtered.length}</span><button type="button" className="stepup-btn" disabled={current===last} onClick={()=>setPage(current+1)}>Next</button></div>}
  </section>;
}
