import React, {useEffect,useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {useKiteStatus} from '../../../hooks/useKite';
import {useIsSimulation} from '../../../store/useViewStore';
import {api} from '../../../utils/api';
import './StepUpQualifiedPane.css';

type Mode='unified'|'sector';
type Preview={status:string;reason:string;contract:{key:string;expiry:string;strike:number;lot_size:number}|null;bid?:number;ask?:number;quote_time?:string;one_lot_cash_inr?:number;round_trip_friction_inr?:number};
type Watch={key:string;symbol:string;sector:string|null;watch_side:'CE'|'PE';ltp:number;entry:number;stop:number;target:number;reward_risk:number;received_at:string;trigger_time:string|null;market_state?:string;sector_state?:string;qualification_reason?:string;option_preview?:Preview};
type Scan={signal_source:string;mode:Mode;market_open:boolean;reason:string|null;watches:Watch[];original_ticker:{expected:number;supported:number;observed:number;unsupported:Record<string,string>;invalid?:Record<string,string>;opening_missing?:number;subscription_issue?:string|null;queue_depth?:number;feed_blocked:boolean;raw_watch_count:number}|null;fresh_count:number;reference_count:number;classification_issue:string|null;live_execution:boolean};
type RuntimeEvidence={schema:string;runtime_source_commit:string|null;checked_at:string;session_date:string;market_phase:string;account_ready:boolean;worker_enrolled:boolean;ticker_connected:boolean;supervisor_last_cycle_at:string|null;context_last_receipt_at:string|null;context_batch_span_seconds:number|null;observed_history_status:string|null;expected_tokens:number;opening_observed:number;invalid_openings:number;queue_depth:number;overflow:boolean;reason:string|null;live_execution:false;profitability_verified:false};
const px=(v:number|undefined)=>typeof v==='number'&&Number.isFinite(v)?v.toFixed(2):'—';

export function StepUpQualifiedPane(){
  const broker=useKiteStatus();
  const sim=useIsSimulation();
  const account=(broker.data as {account_id?:string|null}|undefined)?.account_id??'';
  const enabled=!sim&&!!account&&broker.data?.connected===true;
  const [mode,setMode]=useState<Mode>('unified');
  const [side,setSide]=useState<'ALL'|'CE'|'PE'>('ALL');
  const [now,setNow]=useState(Date.now);
  const [diagnosticsOpen,setDiagnosticsOpen]=useState(false);
  const [copyState,setCopyState]=useState('');
  const evidenceQuery=useQuery<RuntimeEvidence>({queryKey:['stepup-next-runtime-evidence',account],
    queryFn:({signal})=>api.get<RuntimeEvidence>('/api/v1/stepup/next-runtime-status?'+new URLSearchParams({account_id:account}),{signal}),
    enabled:!sim&&!!account&&diagnosticsOpen,retry:false,gcTime:0,refetchInterval:diagnosticsOpen?10000:false});
  const evidence=!sim&&!!account&&diagnosticsOpen&&!evidenceQuery.isError&&evidenceQuery.data?.schema==='stepup-next-runtime-evidence-v1'&&evidenceQuery.data.live_execution===false&&evidenceQuery.data.profitability_verified===false?evidenceQuery.data:undefined;
  useEffect(()=>setCopyState(''),[account,diagnosticsOpen,evidence?.checked_at]);
  useEffect(()=>{const timer=window.setInterval(()=>setNow(Date.now()),1000);return()=>window.clearInterval(timer);},[]);
  const q=useQuery<Scan>({
    queryKey:['stepup-original-scan',account,mode],
    queryFn:({signal})=>api.get<Scan>('/api/v1/stepup/dynamic-scan?'+new URLSearchParams({account_id:account,source:'original',mode}),{signal}),
    enabled,retry:false,refetchInterval:5000,gcTime:0,refetchOnWindowFocus:true
  });
  const data=enabled&&!q.isError&&q.data?.signal_source==='original'&&q.data.mode===mode&&q.data.live_execution===false&&now-q.dataUpdatedAt<=20000?q.data:undefined;
  const coverage=data?.original_ticker;
  const fresh=(r:Watch)=>{const age=now-Date.parse(r.received_at);return Number.isFinite(age)&&age>=0&&age<=10000;};
  const watches=data?.market_open&&coverage&&!coverage.feed_blocked?(data.watches??[]).filter(r=>fresh(r)&&(side==='ALL'||r.watch_side===side)):[];
  const message=!enabled?'Connect a real Kite account.':q.isError?'Scanner unavailable; no cached watches are shown.':!data?'Waiting for fresh broker observations.':!data.market_open?'Market closed. The backend prepares the scanner before the next regular session.':coverage?.feed_blocked?'Ticker evidence incomplete. No qualified watches.':coverage?.opening_missing===coverage?.supported&&!!coverage?.supported?'Opening evidence missing. A complete new session is required.':data.reason??(!watches.length?'No currently qualified watches.':'Original StepUp Next watches; no order execution.');
  return <div className="stepup-panel">
    <div className="stepup-controls" aria-label="StepUp Next qualification">
      <button type="button" className="stepup-btn" aria-pressed={mode==='unified'} onClick={()=>setMode('unified')}>Unified · Top 5</button>
      <button type="button" className="stepup-btn" aria-pressed={mode==='sector'} onClick={()=>setMode('sector')}>Sectoral · Top 2 per sector</button>
      {(['ALL','CE','PE'] as const).map(s=><button key={s} type="button" className="stepup-btn" aria-pressed={side===s} onClick={()=>setSide(s)}>{s}</button>)}
    </div>
    <p className="stepup-next-message" role="status">{message}</p>
    {coverage&&<p className="stepup-next-message">Opening observations {coverage.observed}/{coverage.supported} · Unsupported {Object.keys(coverage.unsupported).length} · Market context {data?.fresh_count}/{data?.reference_count} · Missing opening {coverage.opening_missing??0} · Interrupted/invalid {Object.keys(coverage.invalid??{}).length}</p>}
    {coverage?.subscription_issue&&<p role="status">{coverage.subscription_issue}</p>}
    {data?.classification_issue&&<p role="status">Sector classification unavailable or invalid. Context-dependent watches may be withheld.</p>}
    <div className="stepup-qualified-grid" aria-label="Qualified StepUp Next watches">
      {watches.length?watches.map(r=>{
        const p=r.option_preview, contract=p?.contract;
        const age=p?.quote_time?now-Date.parse(p.quote_time):Infinity;
        const observed=p?.status==='OBSERVED_DEPTH'&&age>=0&&age<=15000;
        const low=Math.min(r.stop,r.target),high=Math.max(r.stop,r.target);
        const pos=(value:number)=>high>low?Math.max(0,Math.min(100,100*(value-low)/(high-low))):50;
        return <article key={r.key} className="stepup-qualified-card" aria-label={r.symbol+' '+r.watch_side+' underlying watch'}>
          <div className="stepup-qualified-head"><div><strong>{r.symbol}</strong><span className="stepup-sub">{r.key} · {r.sector??'Unclassified'}</span></div><strong className={r.watch_side==='CE'?'stepup-cell-buy':'stepup-cell-sell'}>WATCH {r.watch_side}</strong></div>
          <div className="stepup-qualified-contract">{contract?<><strong>{contract.strike} {r.watch_side}</strong><span>{contract.expiry} · Lot {contract.lot_size}</span></>:<span>Option contract unavailable</span>}</div>
          <div className="stepup-qualified-levels"><span>Underlying LTP <strong>{px(r.ltp)}</strong></span><span>R/R <strong>{px(r.reward_risk)}</strong></span></div>
          <div className="stepup-qualified-scale" aria-label={'Underlying stop '+px(r.stop)+', entry '+px(r.entry)+', target '+px(r.target)}>
            <span className="stepup-qualified-marker" style={{left:pos(r.entry)+'%'}} title="Original ladder entry"/>
            <span className="stepup-qualified-spot" style={{left:pos(r.ltp)+'%'}} title="Observed underlying LTP"/>
          </div>
          <div className="stepup-qualified-levels"><span>{r.watch_side==='CE'?'Stop':'Target'} <strong>{px(low)}</strong></span><span>Entry <strong>{px(r.entry)}</strong></span><span>{r.watch_side==='CE'?'Target':'Stop'} <strong>{px(high)}</strong></span></div>
          <div className="stepup-qualified-detail"><span>Market {r.market_state??'UNKNOWN'} · Sector {r.sector_state??'UNKNOWN'}</span><span>Signal {r.trigger_time??'—'} IST</span></div>
          <div className="stepup-qualified-detail">{observed?<><span>Observed bid {px(p?.bid)} · Ask {px(p?.ask)}</span><span>One-lot cash ₹{px(p?.one_lot_cash_inr)} · modeled friction ₹{px(p?.round_trip_friction_inr)}</span></>:<span>Option depth unavailable or stale — no executable option entry</span>}</div>
        </article>;
      }):<p className="stepup-empty">No current qualified watches.</p>}
    </div>
    <details open={diagnosticsOpen} onToggle={e=>setDiagnosticsOpen(e.currentTarget.open)}>
      <summary>Runtime verification</summary>
      <p className="stepup-sub">Read-only worker status. Does not request market quotes or activate orders.</p>
      {evidence?<><div className="stepup-qualified-detail">
        <span>Backend release: {evidence.runtime_source_commit??'UNKNOWN'}</span>
        <span>Session: {evidence.session_date} · {evidence.market_phase}</span>
        <span>Worker: {evidence.worker_enrolled?'Enrolled':'Not enrolled'} · Ticker: {evidence.ticker_connected?'Connected':'Not connected'}</span>
        <span>Opening observations: {evidence.opening_observed}/{evidence.expected_tokens} · Invalid: {evidence.invalid_openings}</span>
        <span>Last worker cycle: {evidence.supervisor_last_cycle_at??'Unavailable'}</span>
        <span>Last context receipt: {evidence.context_last_receipt_at??'Unavailable'} · Batch span: {evidence.context_batch_span_seconds??'—'} s</span>
        <span>History: {evidence.observed_history_status??'Unavailable'} · Queue: {evidence.queue_depth}{evidence.overflow?' · Overflow':''}</span>
        {evidence.reason&&<span>{evidence.reason}</span>}
      </div><button type="button" className="stepup-btn" onClick={async()=>{
        try{await navigator.clipboard.writeText(JSON.stringify(evidence,null,2));setCopyState('Copied.');}
        catch{setCopyState('Clipboard unavailable; select the evidence below.');}
      }}>Copy runtime evidence</button>
      <span role="status">{copyState}</span>
      {copyState.startsWith('Clipboard unavailable')&&<textarea readOnly aria-label="Runtime evidence JSON" value={JSON.stringify(evidence,null,2)}/>}</>:<p role="status">{evidenceQuery.isError?'Runtime endpoint unavailable. Verify the deployed release.':'No current authenticated runtime evidence.'}</p>}
    </details>
  </div>;
}
