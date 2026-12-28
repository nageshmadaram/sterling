import React,{useEffect,useRef,useState} from 'react';
import {useQuery,useQueryClient} from '@tanstack/react-query';
import {api} from '../../../utils/api';
import {useEditionStore} from '../../../studio/editionStore';
import './StepUpQualifiedPane.css';

type Candidate={signal_id:string;key:string;symbol:string;watch_side:'CE'|'PE';qualified_at:string;ltp:number;entry:number;stop:number;target:number;outcome:string;context_state:string;context_reason:string;rank:number|null;actionable:false;live_execution:false};
type Report={rows:Candidate[];row_count:number;row_cap_reached:boolean;candidate_covered:number;reference_covered:number;context_counts:Record<string,number>;context_reasons:Record<string,number>;replay_errors?:Record<string,string>;gate_audit_by_symbol:Record<string,{transitions:number;confirmation_pending:number;momentum_failed:number;reward_risk_failed:number;minute_candidates:number}>;research_only:true;actionable:false;live_execution:false};
type Result={session_date:string;source:string;status:string;reason:string|null;research_only:true;actionable:false;live_execution:false;unified_live_qualified:false;option_economics_verified:false;profitability_verified:false;membership?:string;membership_as_of?:string;candidate_count?:number;supported_count?:number;unsupported?:Record<string,string>;quarantined_count?:number;requested_count?:number;covered_count?:number;reference_count?:number;pending_count?:number;errors?:Record<string,string>;report:Report|null};
const path='/api/v1/stepup/dynamic-minute-history';
const params=(account:string,day:string)=>new URLSearchParams({account_id:account,session_date:day});
const cacheKey=(account:string,day:string)=>['stepup-dynamic-minute-history',account,day];
const valid=(r:Result|undefined,day:string)=>r?.session_date===day&&r.source==='dynamic_minute_close_proxy'&&r.research_only===true&&r.actionable===false&&r.live_execution===false&&r.unified_live_qualified===false&&r.option_economics_verified===false&&r.profitability_verified===false;
const price=(n:number)=>Number.isFinite(n)?n.toFixed(2):'—';
const read=(account:string,day:string,signal?:AbortSignal)=>api.get<Result>(path+'?'+params(account,day),{signal});
async function runDay(account:string,day:string,initial:Result|undefined,signal:AbortSignal,onProgress:(r:Result)=>void){
  let last=initial;
  // At most 1000 listings and 12 per batch; a hard client-side request cap.
  // The server persists each batch; cancel stops further submissions.
  for(let i=0;i<86;i++){
    if(signal.aborted)break;
    const next=await api.post<Result>(path+'/recover?'+params(account,day),{retry_failed:i===0&&!!Object.keys(last?.errors??{}).length},{signal});
    if(signal.aborted)break;
    if(!valid(next,day))throw new Error('Unexpected historical evidence');
    onProgress(next);
    if(next.reason||next.report||next.pending_count===undefined)break;
    if(last&&next.pending_count===last.pending_count&&next.covered_count===last.covered_count&&Object.keys(next.errors??{}).length===Object.keys(last.errors??{}).length)break;
    last=next;
  }
}

export function StepUpDynamicMinuteHistory({account,day,connected}:{account:string;day:string;connected:boolean}){
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const client=useQueryClient();
  const q=useQuery<Result>({queryKey:cacheKey(account,day),queryFn:({signal})=>read(account,day,signal),enabled:!!account,retry:false,staleTime:5*60_000,gcTime:30*60_000,refetchOnWindowFocus:false,refetchOnReconnect:false});
  const r=valid(q.data,day)?q.data:undefined;
  const active=useRef<AbortController|null>(null);
  const [running,setRunning]=useState(false);
  const [error,setError]=useState('');
  const [filter,setFilter]=useState<'ALL'|'QUALIFIED_PROXY'|'REJECTED_PROXY'|'CONTEXT_UNAVAILABLE'>('ALL');
  const [side,setSide]=useState<'ALL'|'CE'|'PE'>('ALL');
  const [search,setSearch]=useState('');
  const [page,setPage]=useState(0);
  useEffect(()=>()=>{active.current?.abort();active.current=null;},[account,day]);
  async function recover(){
    if(active.current||!connected)return;
    const c=new AbortController();active.current=c;setRunning(true);setError('');
    try{await runDay(account,day,r,c.signal,next=>{client.setQueryData(cacheKey(account,day),next);if(next.reason)setError(next.reason);});}
    catch{if(!c.signal.aborted)setError('Recovery request failed. Saved batches can be resumed.');}
    finally{if(active.current===c){active.current=null;setRunning(false);void q.refetch();}}
  }
  const report=r?.report?.research_only===true&&r.report.live_execution===false&&r.report.actionable===false?r.report:undefined;
  const rows=(report?.rows??[]).filter(x=>x.actionable===false&&x.live_execution===false&&(filter==='ALL'||x.context_state===filter)&&(side==='ALL'||x.watch_side===side)&&(x.symbol+' '+x.key).toUpperCase().includes(search.trim().toUpperCase()));
  const last=Math.max(0,Math.ceil(rows.length/20)-1),current=Math.min(page,last);
  return <section className="stepup-signal-content" aria-label="Dynamic universe historical research">
    <div className="stepup-audit-heading"><strong>Dynamic universe · candle reconstruction</strong><span className="stepup-sub">{r?.status??'Archive unavailable'}</span></div>
    <p className="stepup-sub">Current broker membership and sector classification frozen at recovery, not historical membership proof. Completed-minute context is approximate. No tick reconstruction, option fills or net profitability.</p>
    {q.isFetching&&!r&&<p role="status">Reading saved results…</p>}
    {q.isError&&<p role="status">Archive read failed. <button type="button" className="stepup-btn" onClick={()=>void q.refetch()}>Retry read</button></p>}
    {r?.membership_as_of&&<p className="stepup-sub">Universe as of {r.membership_as_of} · {r.candidate_count} candidates · {r.supported_count} supported · {r.reference_count} market references</p>}
    {r?.requested_count!=null&&<p role="status">{r.covered_count??0}/{r.requested_count} complete candle grids · {r.pending_count??0} pending · {Object.keys(r.errors??{}).length} failed · {Object.keys(r.unsupported??{}).length} unsupported</p>}
    {r?.reason&&<p role="status">{r.reason}</p>}
    {error&&error!==r?.reason&&<p role="status">{error}</p>}
    <button type="button" className="stepup-btn" disabled={running||!connected||!!(report&&!Object.keys(r?.errors??{}).length)} onClick={()=>void recover()}>{running?'Recovering…':report?'Retry missing coverage':r?.requested_count?'Resume recovery':'Recover dynamic universe'}</button>
    {running&&<button type="button" className="stepup-btn" onClick={()=>active.current?.abort()}>Stop recovery</button>}
    {!connected&&<p className="stepup-sub">Connect Kite to recover missing data. Saved history remains readable.</p>}
    {r&&Object.keys(r.errors??{}).length>0&&<details><summary>Missing candle grids</summary>{Object.entries(r.errors??{}).map(([k,v])=><div key={k}>{k} · {v}</div>)}</details>}
    {r&&Object.keys(r.unsupported??{}).length>0&&<details><summary>Unsupported ladder policies</summary>{Object.entries(r.unsupported??{}).map(([k,v])=><div key={k}>{k} · {v}</div>)}</details>}
    {report&&<>
      <div className="stepup-qualified-levels"><span>Candidate coverage <strong>{report.candidate_covered}/{r?.supported_count??'—'}</strong></span><span>Market references <strong>{report.reference_covered}/{r?.reference_count??'—'}</strong></span><span>Underlying candidates <strong>{report.row_count}</strong></span><span>Context proxy passed <strong>{report.context_counts.QUALIFIED_PROXY??0}</strong></span></div>
      {report.row_cap_reached&&<p role="status">Row display cap reached. Aggregate counts include all reconstructed candidates.</p>}
      {!!Object.keys(report.replay_errors??{}).length&&<details><summary>Incomplete ladder replay · {Object.keys(report.replay_errors??{}).length} instruments</summary>{Object.entries(report.replay_errors??{}).map(([k,v])=><div key={k}>{k} · {v}</div>)}</details>}
      <div className="stepup-controls su-stepup-history-controls" data-context="dynamic">
        <input className="stepup-input" type="search" aria-label="Search dynamic historical candidates" placeholder="Search symbol" value={search} onChange={e=>{setSearch(e.target.value);setPage(0);}}/>
        <select className="stepup-input" aria-label="Context outcome" value={filter} onChange={e=>{setFilter(e.target.value as typeof filter);setPage(0);}}>
          <option value="ALL">All candidates</option><option value="QUALIFIED_PROXY">Context proxy passed</option><option value="REJECTED_PROXY">Context proxy rejected</option><option value="CONTEXT_UNAVAILABLE">Context unavailable</option>
        </select>
        {studio&&<select className="stepup-input su-stepup-history-side" aria-label="Dynamic historical side" value={side} onChange={e=>{setSide(e.target.value as typeof side);setPage(0);}}><option value="ALL">All sides</option><option value="CE">CE</option><option value="PE">PE</option></select>}
        {(['ALL','CE','PE'] as const).map(v=><button key={v} type="button" className="stepup-btn su-stepup-history-side-button" aria-pressed={side===v} onClick={()=>{setSide(v);setPage(0);}}>{v}</button>)}
      </div>
      <div className="stepup-table-wrap" role="region" aria-label="Dynamic candle research table" tabIndex={0}><table className="stepup-table" aria-label="Dynamic candle research candidates"><thead><tr><th>Symbol</th><th>Side/time</th><th>Close</th><th>Entry</th><th>SL</th><th>Target</th><th>Context proxy</th><th>Underlying outcome</th></tr></thead><tbody>
        {rows.slice(current*20,(current+1)*20).map(x=><tr key={x.signal_id}><td>{x.symbol}<span className="stepup-sub">{x.key}</span></td><td className="stepup-watch-side" data-side={x.watch_side}>{x.watch_side}<span className="stepup-sub">{x.qualified_at.slice(11,19)} IST</span></td><td>{price(x.ltp)}</td><td>{price(x.entry)}</td><td>{price(x.stop)}</td><td>{price(x.target)}</td><td>{x.context_state}<span className="stepup-sub">{x.rank!=null?'#'+x.rank+' · ':''}{x.context_reason}</span></td><td>{x.outcome}</td></tr>)}
      </tbody></table></div>
      {rows.length===0&&<p className="stepup-empty">No matching candidates in the retained candle coverage; not evidence of zero live signals.</p>}
      {rows.length>0&&<div className="stepup-signal-toolbar"><button type="button" className="stepup-btn" disabled={current===0} onClick={()=>setPage(current-1)}>Previous</button><span>{current*20+1}–{Math.min(rows.length,(current+1)*20)} of {rows.length}</span><button type="button" className="stepup-btn" disabled={current===last} onClick={()=>setPage(current+1)}>Next</button></div>}
      <details><summary>Layer rejection and coverage audit</summary>{Object.entries(report.context_reasons).sort((a,b)=>b[1]-a[1]).map(([k,v])=><div key={k}>{k}: {v}</div>)}{Object.entries(report.gate_audit_by_symbol).map(([k,v])=><div key={k}>{k}: {v.transitions} transitions · {v.confirmation_pending} pending confirmation · {v.momentum_failed} momentum rejected · {v.reward_risk_failed} R/R rejected · {v.minute_candidates} minute candidates</div>)}</details>
    </>}
  </section>;
}

export function StepUpDynamicMinuteBatch({account,days,connected}:{account:string;days:string[];connected:boolean}){
  const client=useQueryClient();
  const active=useRef<AbortController|null>(null);
  const [running,setRunning]=useState(false);
  const [notes,setNotes]=useState<Record<string,string>>({});
  const scope=days.join(',');
  useEffect(()=>()=>{active.current?.abort();active.current=null;},[account,scope]);
  async function run(){
    if(active.current||!connected)return;
    const c=new AbortController();active.current=c;setRunning(true);setNotes({});
    try{
      for(const day of days.slice(0,5)){
        if(c.signal.aborted)break;
        try{
          const saved=await read(account,day,c.signal);
          if(c.signal.aborted)break;
          if(!valid(saved,day))throw new Error('Invalid archive');
          const update=(x:Result)=>{client.setQueryData(cacheKey(account,day),x);setNotes(prev=>({...prev,[day]:x.reason??(x.covered_count??0)+'/'+(x.requested_count??'—')+' grids · '+(x.report?x.report.row_count+' candidates':x.status)}));};
          update(saved);
          if(saved.report&&!Object.keys(saved.errors??{}).length)continue;
          let blocked=false;
          await runDay(account,day,saved,c.signal,next=>{update(next);if(next.reason)blocked=true;});
          if(blocked)break;
        }catch{if(!c.signal.aborted)setNotes(prev=>({...prev,[day]:'Request failed; retained progress can be resumed'}));break;}
      }
    }finally{if(active.current===c){active.current=null;setRunning(false);}}
  }
  return <section aria-label="Dynamic universe batch recovery"><button type="button" className="stepup-btn" disabled={running||!connected||!days.length} onClick={()=>void run()}>{running?'Recovering selected sessions…':'Recover dynamic universe · '+Math.min(5,days.length)+' sessions'}</button>{running&&<button type="button" className="stepup-btn" onClick={()=>active.current?.abort()}>Stop recovery</button>}<div role="status">{Object.entries(notes).map(([day,note])=><div key={day}>{day} · {note}</div>)}</div></section>;
}
