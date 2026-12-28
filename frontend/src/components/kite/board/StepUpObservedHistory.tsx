import React,{useEffect,useRef,useState} from 'react';
import {useQuery,useQueryClient} from '@tanstack/react-query';
import {useKiteStatus} from '../../../hooks/useKite';
import {useIsSimulation} from '../../../store/useViewStore';
import {api} from '../../../utils/api';
import {useEditionStore} from '../../../studio/editionStore';
import type {StepUpHistoryResponse,StepUpHistoricalWatch} from '../../../hooks/useStepUp';
import './StepUpQualifiedPane.css';
import {StepUpQualificationAudit,type AuditRow} from './StepUpQualificationAudit';
import {StepUpDynamicMinuteHistory,StepUpDynamicMinuteBatch} from './StepUpDynamicMinuteHistory';

type Row={rank?:number;sector_rank?:number;highlighted?:boolean;observation_id:string;mode:'unified'|'sectoral';key:string;symbol:string;sector:string|null;watch_side:'CE'|'PE';ltp:number;entry:number;stop:number;target:number;reward_risk:number;qualified_at:string;received_at:string;actionable:false;outcome:'NOT_TRACKED'};
type LifecycleEvent={id:string;kind:string;receipt_ms:number;signal_id:[string,number];reason?:string;contract?:{key:string;side:string;lot_size:number};premium_proxy?:number;trade?:{contract:string;side:string;net:number;buy_price_proxy:number;sell_price_proxy:number;exit_reason:string}};
type Reconstructed={source:'original_unified_capture_replay';rows:Row[];candidate_count:number;ticker_supported:number;ticker_seeded:number;frames:number;capacity_reached:boolean;capture_issues:string[];source_commit:string;live_execution:false;actionable:false};
type History={reconstructed_history?:Reconstructed|null;reconstruction_reason?:string|null;adopted_history?:{events:LifecycleEvent[];reason:string|null;capacity_reached:boolean};audit?:AuditRow[];audit_capacity_reached?:boolean;session_date:string;rows:Row[];reason:string|null;live_execution:false;research_only:true;active_state_restorable:false;capacity_reached:boolean};
const dateIst=(offset=0)=>new Date(Date.now()+330*60000+offset*86400000).toISOString().slice(0,10);
const px=(v:number)=>Number.isFinite(v)?v.toFixed(2):'—';
const activeArchiveWindow=()=>{const d=new Date(Date.now()+330*60000),m=d.getUTCHours()*60+d.getUTCMinutes();return d.getUTCDay()>=1&&d.getUTCDay()<=5&&m>=9*60&&m<15*60+31;};
export function StepUpObservedHistory({day,mode}:{day:string;mode:'unified'|'sectoral'}){
  const broker=useKiteStatus();
  const sim=useIsSimulation();
  const account=(broker.data as {account_id?:string|null}|undefined)?.account_id??'';
  const enabled=!sim&&!!account&&day>=dateIst(-89)&&day<=dateIst();
  const q=useQuery<History>({queryKey:['stepup-observed-history',account,day],
    queryFn:({signal})=>api.get<History>('/api/v1/stepup/next-observed-history?'+new URLSearchParams({account_id:account,session_date:day}),{signal}),
    enabled,retry:false,refetchInterval:day===dateIst()&&activeArchiveWindow()?30000:false,gcTime:30*60_000,staleTime:day===dateIst()&&activeArchiveWindow()?0:5*60_000,refetchOnWindowFocus:day===dateIst()&&activeArchiveWindow()});
  const result=enabled&&!q.isError&&q.data?.session_date===day&&q.data.research_only===true&&q.data.live_execution===false&&q.data.active_state_restorable===false?q.data:undefined;
  const [showDetails,setShowDetails]=useState(false);
  const rows=(result?.rows??[]).filter(r=>r.mode===mode&&r.actionable===false&&r.outcome==='NOT_TRACKED').sort((a,b)=>b.qualified_at.localeCompare(a.qualified_at)||(a.rank??Infinity)-(b.rank??Infinity)||a.key.localeCompare(b.key));
  if(mode==='sectoral') {
  return <div className="stepup-signal-content su-stepup-sectoral-history">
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
  return <div className="stepup-signal-content su-stepup-unified-history">
    {!enabled?<p role="status">Select an account and valid session.</p>:q.isError?<p role="status">History unavailable.</p>:q.isFetching&&!result?<p role="status">Loading signals…</p>:null}
    {result&&<HistorySignals key={account+':'+day+':'+mode} day={day} mode={mode} result={result} rows={rows}/>}
    {mode==='unified'&&day<dateIst()&&enabled&&result&&<StepUpDynamicMinuteHistory key={account+':dynamic:'+day} account={account} day={day} connected={broker.data?.connected===true}/>}
    {mode==='unified'&&day<dateIst()&&enabled&&result&&<MinuteRecovery key={account+':'+day} day={day} account={account} initiallyOpen={false}/>}
    {result&&<details key={account+day} className="stepup-watch-details" onToggle={e=>setShowDetails(e.currentTarget.open)}>
      <summary>Data details</summary>
      {showDetails&&<>
      <p className="stepup-sub">Recorded observations are not broker fills. Retention: up to 90 days.</p>
      {result.capacity_reached&&<p role="status">History storage cap reached; records may be incomplete.</p>}
      {result.adopted_history?.capacity_reached&&<p role="status">Option archive capacity reached.</p>}
      {result.reason&&<p className="stepup-sub">{result.reason}</p>}
      {mode==='unified'&&result.adopted_history?.reason&&<p className="stepup-sub">{result.adopted_history.reason}</p>}
      <StepUpQualificationAudit key={day+mode} rows={result.audit?.length?result.audit:undefined} mode={mode} historical capacity={result.audit_capacity_reached}/>
      </>}
    </details>}
  </div>;
}


type RangeDay={day:string;qualified_count:number|null;audit_count:number;adopted_entries:number|null;reconstructed_count?:number|null;prior_trading_session?:boolean|null;minute_proxy_symbols?:number|null;minute_proxy_count?:number|null;capacity_reached:boolean;reason:string|null};
type RangeResponse={from_date:string;to_date:string;offset:number;mode:string;days:RangeDay[];total_days:number;next_offset:number|null;reason:string|null;live_execution:false};
export function StepUpObservedRange({from,to,mode}:{from:string;to:string;mode:'unified'|'sectoral'}){
  const broker=useKiteStatus(),sim=useIsSimulation();
  const account=(broker.data as {account_id?:string|null}|undefined)?.account_id??'';
  const [offset,setOffset]=useState(0);
  const [selected,setSelected]=useState('');
  const client=useQueryClient();
  const recovery=useRef<AbortController|null>(null);
  const [recovering,setRecovering]=useState(false);
  const [receipts,setReceipts]=useState<string[]>([]);
  useEffect(()=>{
    setRecovering(false);setReceipts([]);
    return ()=>{recovery.current?.abort();recovery.current=null;};
  },[account,from,to,mode,offset]);
  const enabled=!sim&&!!account&&from>=dateIst(-89)&&from<=to&&to<=dateIst();
  const q=useQuery<RangeResponse>({queryKey:['stepup-history-range',account,from,to,mode,offset],
    queryFn:({signal})=>api.get<RangeResponse>('/api/v1/stepup/next-observed-history-range?'+new URLSearchParams({account_id:account,from_date:from,to_date:to,mode,offset:String(offset)}),{signal}),
    enabled,retry:false,gcTime:30*60_000,staleTime:to===dateIst()&&activeArchiveWindow()?0:5*60_000,refetchOnWindowFocus:to===dateIst()&&activeArchiveWindow(),refetchInterval:to===dateIst()&&activeArchiveWindow()?30000:false});
  const result=enabled&&!q.isError&&q.data?.from_date===from&&q.data.to_date===to&&q.data.mode===mode&&q.data.offset===offset&&q.data.live_execution===false?q.data:undefined;
  const batch=(result?.days??[]).filter(d=>d.prior_trading_session===true&&d.minute_proxy_symbols!==42).slice(0,5);
  async function recoverBatch(){
    if(!enabled||mode!=='unified'||broker.data?.connected!==true||!batch.length||recovery.current)return;
    const controller=new AbortController();
    recovery.current=controller;setRecovering(true);setReceipts([]);
    try{
      for(const d of batch){
        if(controller.signal.aborted)break;
        try{
          const response=await api.get<StepUpHistoryResponse>('/api/v1/stepup/signals?'+new URLSearchParams({account_id:account,history_date:d.day,minute_only:'true',refresh:'true'}),{signal:controller.signal});
          if(controller.signal.aborted)break;
          const x=response.next_strategy;
          if(response.session_date!==d.day||!x||x.research_only!==true||x.live_execution!==false||x.option_economics_verified!==false||x.profitability_verified!==false){
            setReceipts(prev=>[...prev,d.day+' · '+(response.reason??'Evidence unavailable')]);continue;
          }
          client.setQueryData(['stepup-unified-minute-recovery',account,d.day],response);
          setReceipts(prev=>[...prev,d.day+' · '+(x.minute_proxy_symbols??0)+'/42 covered · '+(x.minute_proxy_signals?.length??0)+' underlying candidates · '+(x.minute_cache_status??'Storage unverified')+(response.reason?' · '+response.reason:'')]);
          if(response.reason==='HISTORICAL_RECOVERY_DEFERRED_DURING_MARKET')break;
        }catch{
          if(!controller.signal.aborted)setReceipts(prev=>[...prev,d.day+' · Request failed; retry missing coverage later']);
        }
      }
      if(!controller.signal.aborted)await q.refetch();
    }finally{
      if(recovery.current===controller){recovery.current=null;setRecovering(false);}
    }
  }
  return <div className="stepup-signal-content">
    <p className="stepup-sub">{from===dateIst()?'Today':from} – {to===dateIst()?'Today':to} · Select a session to view its signals.</p>
    {!enabled?<p role="status">Select a real account and valid range.</p>:q.isError?<p role="status">Range history unavailable.</p>:q.isFetching&&!result?<p role="status">Loading sessions…</p>:null}
    {result?.reason&&<p role="status">{result.reason}</p>}
    {mode==='unified'&&result&&<StepUpDynamicMinuteBatch account={account} days={result.days.filter(d=>d.prior_trading_session===true).map(d=>d.day)} connected={broker.data?.connected===true}/>}
    {mode==='unified'&&result&&<details className="stepup-watch-details"><summary>Legacy 42-instrument comparator recovery</summary><section aria-label="Batch candle recovery">
      <button type="button" className="stepup-btn" disabled={recovering||!batch.length||broker.data?.connected!==true} onClick={()=>void recoverBatch()}>Recover {batch.length} incomplete trading sessions</button>
      {recovering&&<button type="button" className="stepup-btn" onClick={()=>recovery.current?.abort()}>Stop recovery</button>}
      <p className="stepup-sub">Up to five sessions per batch, one date at a time. Reuse saved coverage; no live entries or historical option fills. Broker recovery is deferred during regular market hours.</p>
      <div role="status">{receipts.map(line=><div key={line}>{line}</div>)}</div>
    </section></details>}
    {result?.days.map(d=><div key={d.day} className="stepup-range-session">
      <button type="button" className="stepup-btn stepup-range-row" aria-expanded={selected===d.day} onClick={()=>setSelected(selected===d.day?'':d.day)}>
        <strong>{d.day===dateIst()?'Today':d.day}</strong><span>{d.qualified_count===null?'Qualification evidence unavailable':d.qualified_count+' recorded qualifications'}</span>
        {mode==='unified'&&<span>{d.adopted_entries===null?'Option history unavailable':d.adopted_entries+' recorded entries'}</span>}
        {mode==='unified'&&d.reconstructed_count!=null&&<span>{d.reconstructed_count} reconstructed Unified qualifications</span>}
        {mode==='unified'&&d.minute_proxy_symbols!=null&&<span>{d.minute_proxy_count??0} minute-close candidates · {d.minute_proxy_symbols}/42 covered</span>}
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


type DisplaySignal={id:string;symbol:string;side:'CE'|'PE'|null;time:string;ltp?:number|null;entry?:number|null;stop?:number|null;target?:number|null;outcome:string;detail?:string;contract?:string};
type HistorySource='options'|'qualified'|'reconstructed';
const sourceLabels:Record<HistorySource,string>={options:'Unified modeled option entries',qualified:'Qualified underlying',reconstructed:'Reconstructed Unified · underlying'};
const pageSize=10;
const displayPrice=(v:number|null|undefined)=>typeof v==='number'?px(v):'—';
function uniqueSignals(rows:DisplaySignal[]){
  const seen=new Set<string>();
  return rows.filter(r=>{if(seen.has(r.id))return false;seen.add(r.id);return true;});
}
function HistorySignals({day,mode,result,rows}:{day:string;mode:'unified'|'sectoral';result:History;rows:Row[]}){
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const [layout,setLayout]=useState<'list'|'cards'>('list');
  const [chosen,setChosen]=useState<HistorySource|null>(null);
  const [search,setSearch]=useState('');
  const [side,setSide]=useState<'ALL'|'CE'|'PE'>('ALL');
  const [page,setPage]=useState(0);
  const events=mode==='unified'?(result.adopted_history?.events??[]):[];
  const opens=events.filter(e=>e.kind==='PAPER_OPEN');
  const capture=result.reconstructed_history;
  const reconstructedAvailable=mode==='unified'&&!!capture&&capture.source==='original_unified_capture_replay'&&capture.live_execution===false&&capture.actionable===false;
  const defaultSource:HistorySource=opens.length?'options':rows.length?'qualified':reconstructedAvailable?'reconstructed':'qualified';
  const source=(chosen==='options'&&!opens.length)||(chosen==='reconstructed'&&!reconstructedAvailable)?defaultSource:chosen??defaultSource;
  const closed=new Map(events.filter(e=>e.kind==='PAPER_CLOSED').map(e=>[JSON.stringify(e.signal_id),e]));
  const unresolved=new Map(events.filter(e=>e.kind==='PAPER_UNRESOLVED').map(e=>[JSON.stringify(e.signal_id),e]));
  const optionRows:DisplaySignal[]=[...opens].sort((a,b)=>b.receipt_ms-a.receipt_ms).map(e=>{
    const exit=closed.get(JSON.stringify(e.signal_id)),contract=e.contract?.key??exit?.trade?.contract;
    const direction=e.contract?.side??exit?.trade?.side;
    return {id:JSON.stringify(e.signal_id),symbol:e.signal_id[0],contract,side:direction==='CE'||direction==='PE'?direction:null,time:new Date(e.receipt_ms).toLocaleTimeString('en-GB',{timeZone:'Asia/Kolkata'}),entry:e.premium_proxy??exit?.trade?.buy_price_proxy,outcome:exit?.trade?.exit_reason??(unresolved.has(JSON.stringify(e.signal_id))?'Unresolved — no observed exit':'Entry observed (modeled)'),detail:exit?.trade?'Modeled exit '+px(exit.trade.sell_price_proxy)+' · Net ₹'+px(exit.trade.net):unresolved.get(JSON.stringify(e.signal_id))?.reason};
  });
  const qualifiedRows:DisplaySignal[]=rows.map(r=>({id:r.observation_id,symbol:r.symbol,contract:r.key,side:r.watch_side,time:r.qualified_at.slice(11,19),ltp:r.ltp,entry:r.entry,stop:r.stop,target:r.target,outcome:'Not tracked',detail:(r.rank!=null?'Rank #'+r.rank+' · ':'')+'R/R '+px(r.reward_risk)}));
  const reconstructed:DisplaySignal[]=(reconstructedAvailable?capture!.rows:[]).filter(r=>r.mode===mode&&r.actionable===false&&r.outcome==='NOT_TRACKED'&&r.qualified_at.startsWith(day+'T')).sort((a,b)=>b.qualified_at.localeCompare(a.qualified_at)).map(r=>({id:r.observation_id,symbol:r.symbol,contract:r.key,side:r.watch_side,time:r.qualified_at.slice(11,19),ltp:r.ltp,entry:r.entry,stop:r.stop,target:r.target,outcome:'Reconstructed · not tracked',detail:(r.rank!=null?'Rank #'+r.rank+' · ':'')+'R/R '+px(r.reward_risk)}));
  const all=uniqueSignals(source==='options'?optionRows:source==='qualified'?qualifiedRows:reconstructed);
  const filtered=all.filter(r=>(side==='ALL'||side===r.side)&&(r.symbol+' '+(r.contract??'')).toUpperCase().includes(search.trim().toUpperCase()));
  const last=Math.max(0,Math.ceil(filtered.length/pageSize)-1), current=Math.min(page,last);
  const visible=filtered.slice(current*pageSize,(current+1)*pageSize);
  const sources:HistorySource[]=[...(opens.length?['options' as const]:[]),'qualified',...(reconstructedAvailable?['reconstructed' as const]:[])];
  return <section aria-label="Historical signals" className="stepup-signal-content">
    <div className="stepup-signal-toolbar">
      <strong>{source==='qualified'&&!rows.length&&!result.audit?.length?'Signals —':all.length+' signals'}</strong>
      {sources.length>1?<select className="stepup-input" aria-label="Signal source" value={source} onChange={e=>{setChosen(e.target.value as HistorySource);setPage(0);}}>{sources.map(v=><option key={v} value={v}>{sourceLabels[v]}</option>)}</select>:<span className="stepup-sub">{sourceLabels[source]}</span>}
      <button type="button" className="stepup-btn" aria-label={layout==='list'?'Switch to card view':'Switch to list view'} title={layout==='list'?'Card view':'List view'} onClick={()=>setLayout(layout==='list'?'cards':'list')}>
        <svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5">{layout==='list'?<><rect x="1.5" y="1.5" width="5" height="5" rx="1"/><rect x="9.5" y="1.5" width="5" height="5" rx="1"/><rect x="1.5" y="9.5" width="5" height="5" rx="1"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/></>:<><path d="M1 3h14M1 8h14M1 13h14"/></>}</svg>
      </button>
    </div>
    <div className="stepup-controls su-stepup-history-controls">
      <input className="stepup-input" type="search" aria-label="Search historical signals" placeholder="Search symbol" value={search} onChange={e=>{setSearch(e.target.value);setPage(0);}}/>
      {studio&&<select className="stepup-input su-stepup-history-side" aria-label="Historical signal side" value={side} onChange={e=>{setSide(e.target.value as typeof side);setPage(0);}}><option value="ALL">All sides</option><option value="CE">CE</option><option value="PE">PE</option></select>}
      {(['ALL','CE','PE'] as const).map(v=><button type="button" key={v} className="stepup-btn su-stepup-history-side-button" aria-pressed={side===v} onClick={()=>{setSide(v);setPage(0);}}>{v}</button>)}
    </div>
    {(result.capacity_reached||(source==='options'&&result.adopted_history?.capacity_reached)||(source==='reconstructed'&&capture?.capacity_reached))&&<span className="stepup-sub">Partial archive</span>}
    {source==='reconstructed'&&capture&&<span className="stepup-sub">{capture.candidate_count} eligible candidates · Opening ticker coverage {capture.ticker_seeded}/{capture.ticker_supported} · {capture.frames} captured frames · Replayed Unified qualification, not recorded live signals or fills{capture.capacity_reached||capture.capture_issues.length?' · Partial evidence':''}</span>}
    {source==='reconstructed'&&capture?.capture_issues.length? <p className="stepup-sub">{capture.capture_issues.join(' · ')}</p>:null}
    {source==='qualified'&&!rows.length&&<p className="stepup-empty">{result.audit?.length?'No qualified observations recorded; inspect the stage audit.':'Unified historical evidence unavailable for this session. No zero-signal conclusion can be made.'}</p>}
    {source==='qualified'&&!rows.length&&!reconstructedAvailable&&<p className="stepup-sub">Recovery requires a date-specific Unified capture with original ticker and market/sector context. Dynamic-universe minute-close research is available below as a separate approximation, not a genuine Unified qualification.</p>}
    {source==='reconstructed'&&!all.length&&<p className="stepup-empty">No qualifications recovered from the retained capture. Coverage limitations may apply.</p>}
    {all.length>0&&!filtered.length&&<p className="stepup-empty">No matching signals.</p>}
    {visible.length>0&&(layout==='list'?<div className="stepup-table-wrap" role="region" aria-label="Historical signal table" tabIndex={0}><table className="stepup-table" aria-label="Historical signal list">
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
  const [retrying,setRetrying]=useState(false);
  const client=useQueryClient();
  const q=useQuery<StepUpHistoryResponse>({queryKey:['stepup-unified-minute-recovery',account,day],
    queryFn:({signal})=>api.get<StepUpHistoryResponse>('/api/v1/stepup/signals?'+new URLSearchParams({account_id:account,history_date:day,minute_only:'true'}),{signal}),
    enabled:open,retry:false,staleTime:30*60_000,gcTime:30*60_000,refetchOnWindowFocus:false,refetchOnReconnect:false});
  const response=open&&!q.isError&&q.data?.session_date===day?q.data:undefined;
  async function retryMissing(){
    setRetrying(true);
    try{
      const value=await api.get<StepUpHistoryResponse>('/api/v1/stepup/signals?'+new URLSearchParams({account_id:account,history_date:day,minute_only:'true',refresh:'true'}));
      if(value.session_date===day)client.setQueryData(['stepup-unified-minute-recovery',account,day],value);
    }finally{setRetrying(false);}
  }
  const data=response?.next_strategy;
  const valid=data?.research_only===true&&data.live_execution===false&&data.option_economics_verified===false&&data.profitability_verified===false?data:undefined;
  const audit=valid?.minute_proxy_gate_audit;
  const gateAudit=audit?.source==='completed_minute_close_proxy'&&audit.live_execution===false&&audit.unified_qualified===false?audit:undefined;
  const gateRows=Object.entries(gateAudit?.by_symbol??{}).flatMap(([symbol,decisions])=>decisions.map(d=>({...d,symbol})));
  const candidates=valid?.minute_proxy_signals??[];
  const rows=candidates.filter(r=>validMinuteRow(r,day)).sort((a,b)=>b.qualified_at.localeCompare(a.qualified_at));
  return <section className="stepup-signal-content">
    <div className="stepup-audit-heading"><strong>Historical reconstruction · underlying only</strong><span className="stepup-sub">Not Unified-qualified</span></div>
    <p className="stepup-next-message">Reconstruct from completed broker candles using the original fixed-universe StepUp comparator. Market/sector qualification, historical option premiums, fills and net profitability are not established. Viewing an archived date does not fetch candles; use Recover missing coverage for an explicit broker request.</p>
    <button type="button" className="stepup-btn" aria-expanded={open} onClick={()=>setOpen(!open)}>{open?'Hide reconstruction':'View saved reconstruction'}</button>
    {open&&<>
      {q.isFetching&&<p role="status">Reading saved historical results…</p>}
      {q.isError&&<><p role="status">Historical archive read failed. Retry the archive read.</p><button type="button" className="stepup-btn" disabled={q.isFetching} onClick={()=>void q.refetch()}>Retry archive read</button></>}
      {response?.reason&&<p role="status">{response.reason}</p>}
      {valid&&<p className="stepup-sub">Archive: {valid.minute_cache_status??'Unverified'}</p>}
      {valid&&(valid.minute_proxy_symbols!==42||valid.minute_cache_status!=='RETAINED')&&<button type="button" className="stepup-btn" disabled={retrying||q.isFetching} onClick={()=>void retryMissing().catch(()=>{setRetrying(false);})}>{retrying?'Recovering missing coverage…':'Recover missing coverage'}</button>}
      {response&&!valid&&<p role="status">No verified reconstruction response.</p>}
      {valid&&<><div className="stepup-audit-heading"><strong>{rows.length} reconstructed underlying signals</strong><span className="stepup-sub">{valid.minute_proxy_symbols??'—'} of 42 legacy instruments covered</span></div>
      {Object.keys(valid.minute_proxy_errors??{}).length>0&&<p role="status">Partial broker coverage: {Object.keys(valid.minute_proxy_errors??{}).length} instruments unavailable.</p>}
      {rows.length!==candidates.length&&<p role="status">Some records failed historical evidence validation and are excluded.</p>}
      {gateAudit&&<details className="stepup-watch-details">
        <summary>Minute-close qualification audit · {gateRows.length} observed transitions</summary>
        <p className="stepup-sub">Last evaluated candle per transition. Independent proxy outcomes, not exact live ticker decisions.</p>
        <div className="stepup-qualified-levels">
          <span>Confirmed <strong>{gateRows.filter(r=>r.confirmation==='PASS').length}</strong></span>
          <span>Momentum rejected <strong>{gateRows.filter(r=>r.momentum==='FAIL').length}</strong></span>
          <span>R/R rejected <strong>{gateRows.filter(r=>r.reward_risk==='FAIL').length}</strong></span>
          <span>Proxy qualified <strong>{gateRows.filter(r=>r.disposition==='MINUTE_PROXY_QUALIFIED').length}</strong></span>
        </div>
        <p className="stepup-sub">Counts can overlap. Exact live confirmation, momentum, stock/market/sector context, acceleration and option economics were not reconstructed.</p>
        {Object.entries(gateAudit.by_symbol).map(([symbol,decisions])=><details key={symbol}>
          <summary>{symbol} · {decisions.length} minute transitions</summary>
          {decisions.map(r=><div className="stepup-qualified-detail" key={r.transition}>
            {r.transition_at.slice(11,19)} IST · {r.direction??'—'} · confirm {r.confirmation} · momentum {r.momentum} · R/R {r.reward_risk} · {r.disposition}
          </div>)}
        </details>)}
      </details>}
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
