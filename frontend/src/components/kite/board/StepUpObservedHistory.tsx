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
  const rows=(result?.rows??[]).filter(r=>r.mode===mode&&r.actionable===false&&r.outcome==='NOT_TRACKED').sort((a,b)=>b.qualified_at.localeCompare(a.qualified_at)||(a.rank??Infinity)-(b.rank??Infinity)||a.key.localeCompare(b.key));
  return <div className="stepup-signal-content">
    <p className="stepup-next-message">{day===dateIst()?'Today':day} · Recorded observations, not actual broker fills. Retention: up to 90 days.</p>
    {!enabled?<p role="status">Select an account and valid session.</p>:q.isError?<p role="status">Recorded history unavailable.</p>:q.isFetching&&!result?<p role="status">Loading recorded qualifications…</p>:null}
    {result?.capacity_reached&&<p role="status">History storage cap reached; later observations may be absent.</p>}
    {result?.reason&&result.reason!=='NO_RECORDED_QUALIFICATIONS'&&result.reason!=='NO_RECORDED_EVIDENCE'&&<p role="status">{result.reason}</p>}
    {mode==='unified'&&result&&<><div className="stepup-audit-heading"><strong>Recorded Unified option signals</strong><span className="stepup-sub">{result.adopted_history?.reason===null?result.adopted_history.events.filter(e=>e.kind==='PAPER_OPEN').length:'—'} entries</span></div>
      {result.adopted_history?.capacity_reached&&<p role="status">Option signal archive reached its storage limit.</p>}
      {result.adopted_history?.events.length?<div className="stepup-qualified-grid">{[...result.adopted_history.events].reverse().map(e=><article className="stepup-qualified-card" key={e.id}>
        <strong>{e.contract?.key??e.trade?.contract??e.signal_id[0]}</strong>
        <div className="stepup-qualified-detail">{e.kind==='PAPER_OPEN'?'Entry observed':e.kind==='PAPER_CLOSED'?'Exit observed':e.kind} · {new Date(e.receipt_ms).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata'})} IST</div>
        {e.premium_proxy!=null&&<span>Modeled entry {px(e.premium_proxy)}</span>}
        {e.trade&&<span>Modeled net ₹{px(e.trade.net)} · {e.trade.exit_reason}</span>}
        {e.reason&&<span>{e.reason}</span>}
      </article>)}</div>:<p className="stepup-empty">{result.adopted_history?.reason==='ADOPTED_HISTORY_UNAVAILABLE'?'Adopted archive unavailable; entry count unknown.':result.adopted_history?.reason===null?'No recorded entry events for this date.':'No retained adopted option-signal evidence for this date.'}</p>}</>}
    <div className="stepup-audit-heading"><strong>Recorded underlying qualifications</strong><span className="stepup-sub">{result?.rows.length||result?.audit?.length?rows.length:'—'} · rank at observation</span></div>
    <div className="stepup-qualified-grid">{rows.map(r=><article className={"stepup-qualified-card"+(r.highlighted?" stepup-ranked-highlight":"")} key={r.observation_id}>
      <div className="stepup-qualified-head"><div><strong>{r.rank!=null&&<span className="stepup-rank">#{r.rank} </span>}{r.symbol}</strong><span className="stepup-sub">{r.key} · {r.sector??'Unclassified'}</span></div><strong className="stepup-watch-side" data-side={r.watch_side}>{r.watch_side} · Historical</strong></div>
      <div className="stepup-qualified-levels"><span>Observed underlying <strong>{px(r.ltp)}</strong></span><span>R/R <strong>{px(r.reward_risk)}</strong></span></div>
      <div className="stepup-qualified-levels"><span>Stop <strong>{px(r.stop)}</strong></span><span>Entry <strong>{px(r.entry)}</strong></span><span>Target <strong>{px(r.target)}</strong></span></div>
      <div className="stepup-qualified-detail">Recorded at {r.qualified_at.slice(11,19)} IST · Outcome not tracked</div>
    </article>)}</div>
    {result&&!rows.length&&<p className="stepup-empty">{result.audit?.length?"No qualified observations recorded for this mode; see stage audit below.":"Historical evidence unavailable for this session. No zero-signal conclusion can be made."}</p>}
    {mode==='unified'&&day<dateIst()&&enabled&&result&&<MinuteRecovery key={day+account} day={day} account={account} initiallyOpen={!rows.length&&broker.data?.connected===true}/>}
    <StepUpQualificationAudit key={day+mode} rows={result?.audit?.length?result.audit:undefined} mode={mode} historical capacity={result?.audit_capacity_reached}/>
    {mode==='unified'&&day<dateIst()&&enabled&&result&&!rows.length&&<LegacyRecords key={day+account} day={day} account={account}/>}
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
function MinuteRecovery({day,account,initiallyOpen}:{day:string;account:string;initiallyOpen:boolean}){
  const [open,setOpen]=useState(initiallyOpen);
  const q=useQuery<StepUpHistoryResponse>({queryKey:['stepup-unified-minute-recovery',account,day],
    queryFn:({signal})=>api.get<StepUpHistoryResponse>('/api/v1/stepup/signals?'+new URLSearchParams({account_id:account,history_date:day}),{signal}),
    enabled:open,retry:false,staleTime:5*60_000,gcTime:5*60_000,refetchOnWindowFocus:false,refetchOnReconnect:false});
  const response=open&&!q.isError&&q.data?.session_date===day?q.data:undefined;
  const data=response?.next_strategy;
  const valid=data?.research_only===true&&data.live_execution===false&&data.option_economics_verified===false&&data.profitability_verified===false?data:undefined;
  const candidates=valid?.minute_proxy_signals??[];
  const rows=candidates.filter(r=>validMinuteRow(r,day)).sort((a,b)=>b.qualified_at.localeCompare(a.qualified_at));
  return <section className="stepup-signal-content">
    <div className="stepup-audit-heading"><strong>Historical reconstruction · underlying only</strong><span className="stepup-sub">Not Unified-qualified</span></div>
    <p className="stepup-next-message">Reconstruct from completed broker candles using the original fixed-universe StepUp comparator. Market/sector qualification, historical option premiums, fills and net profitability are not established.</p>
    <button type="button" className="stepup-btn" aria-expanded={open} onClick={()=>setOpen(!open)}>{open?'Hide reconstruction':'Reconstruct from broker candles'}</button>
    {open&&<>
      {q.isFetching&&<p role="status">Retrieving completed candles and replaying the original strategy…</p>}
      {q.isError&&<><p role="status">Historical replay request failed. Verify Kite connection or retry.</p><button type="button" className="stepup-btn" disabled={q.isFetching} onClick={()=>void q.refetch()}>Retry reconstruction</button></>}
      {response?.reason&&<p role="status">{response.reason}</p>}
      {response&&!valid&&<p role="status">No verified reconstruction response.</p>}
      {valid&&<><div className="stepup-audit-heading"><strong>{rows.length} reconstructed underlying signals</strong><span className="stepup-sub">{valid.minute_proxy_symbols??'—'} of 42 legacy instruments covered</span></div>
      {Object.keys(valid.minute_proxy_errors??{}).length>0&&<p role="status">Partial broker coverage: {Object.keys(valid.minute_proxy_errors??{}).length} instruments unavailable.</p>}
      {rows.length!==candidates.length&&<p role="status">Some records failed historical evidence validation and are excluded.</p>}
      {!rows.length&&<p className="stepup-empty">{valid.minute_proxy_symbols===42?'No minute-close signals in the covered legacy universe.':'Reconstructed signal count is incomplete or unavailable.'}</p>}
      <div className="stepup-qualified-grid">{rows.map(r=><article className="stepup-qualified-card" key={r.signal_id}>
        <div className="stepup-qualified-head"><div><strong>{r.symbol}</strong><span className="stepup-sub">Original StepUp · underlying</span></div><strong className="stepup-watch-side" data-side={r.watch_side}>{r.watch_side} · Replay</strong></div>
        <div className="stepup-qualified-levels"><span>Observed close <strong>{px(r.ltp!)}</strong></span><span>R/R <strong>{px(r.reward_risk??NaN)}</strong></span></div>
        <div className="stepup-qualified-levels"><span>Stop <strong>{px(r.stop!)}</strong></span><span>Entry <strong>{px(r.entry!)}</strong></span><span>Target <strong>{px(r.target!)}</strong></span></div>
        <div className="stepup-qualified-detail">{r.qualified_at.slice(11,19)} IST · {minuteOutcomes[r.outcome??'']??'Outcome unavailable'}{r.outcome_at?' · '+r.outcome_at.slice(11,19)+' IST':''}</div>
      </article>)}</div></>}
    </>}
  </section>;
}
