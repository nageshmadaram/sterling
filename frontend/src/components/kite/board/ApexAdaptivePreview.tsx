import {useEffect,useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../../../utils/api';

export type AdaptiveQuote={quote_ms:number;exchange_ms:number;ltp:string|null;bid?:string;ask?:string};
export type AdaptiveSignal={
  signal_id:string;symbol:string;underlying:string;token:number;side:'CE'|'PE';strike:string;
  expiry:string;entry:string;stop:string;active_stop:string;target:string;timestamp_ms:number;
  last_quote_ms:number;spot_at_signal:string;option_ltp?:string|null;option_bid?:string;
  last_observed_option_ltp?:string|null;target_reached:number;outcome_state:string;
  exit_reference?:string;net_points?:string;planned_risk_rupees?:string;coverage_end_reason?:string;
};
export type AdaptiveSnapshot={policy:string;execution:string;active:AdaptiveSignal[];diagnostics:Record<string,number>};
type History={account_scope:string|null;session_date:string;state:string;signals:AdaptiveSignal[];total:number;policy:string;execution:string};
type Props={scope:string;day:string;enabled:boolean;reason?:string|null;currentSession:boolean;
  snapshot?:AdaptiveSnapshot;options?:Record<string,AdaptiveQuote>;stocks?:Record<string,AdaptiveQuote>};
const finite=(v:string|null|undefined):v is string=>typeof v==='string'&&v.trim()!==''&&Number.isFinite(Number(v));
const price=(v:string|null|undefined)=>finite(v)&&Number(v)>0?v:undefined;
const stamp=(ms:number)=>Number.isFinite(ms)?new Date(ms).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata',hour12:false}):'Unknown';
const stateLabels:Record<string,string>={STOP_OBSERVED:'Stop observed',TRAIL_OBSERVED:'Protective exit observed',
  STRUCTURE_EXIT_OBSERVED:'Structure exit observed',HORIZON_EXIT_OBSERVED:'Horizon exit observed',
  TARGET_DELAYED_EXIT_OBSERVED:'Target exit observed',COVERAGE_INTERRUPTED:'Coverage interrupted'};
const PAGE=100;

export function ApexAdaptivePreview({scope,day,enabled,reason,currentSession,snapshot,options,stocks}:Props){
  const [open,setOpen]=useState(enabled);
  const [offset,setOffset]=useState(0);
  useEffect(()=>{if(enabled)setOpen(true);},[enabled]);
  const history=useQuery({queryKey:['apex-adaptive-preview',scope,day,offset],
    queryFn:({signal})=>api.get<History>('/api/v1/apex/signals/adaptive-history?session_date='+encodeURIComponent(day)+'&limit='+PAGE+'&offset='+offset,{signal}),
    enabled:open&&!!scope&&!!day,retry:false,gcTime:0,refetchOnMount:'always',
    refetchInterval:currentSession&&open&&enabled?5000:false});
  const saved=history.isSuccess&&!history.isError&&history.data.account_scope===scope&&history.data.session_date===day&&history.data.state==='RECORDED'&&history.data.policy==='APEX_C5_PREVIEW_V1'?history.data:undefined;
  const accessDenied=[401,403].includes((history.error as {status?:number}|null)?.status??0);
  const live=new Map((currentSession&&!accessDenied?snapshot?.active??[]:[]).map(row=>[row.signal_id,row]));
  const rows=new Map((saved?.signals??[]).map(row=>[row.signal_id,live.get(row.signal_id)??row]));
  if(offset===0&&currentSession)for(const [id,row] of live)rows.set(id,row);
  const visible=[...rows.values()].sort((a,b)=>b.timestamp_ms-a.timestamp_ms||a.signal_id.localeCompare(b.signal_id)).slice(0,PAGE);
  return <details className="apx-disclosure" open={open} onToggle={e=>setOpen(e.currentTarget.open)}>
    <summary>Adaptive signals · Experimental</summary>
    <div className="apx-disclosure-body">
      <p className="apx-mode-note">Wider initial stop · Net-point target · Delayed entry · Quote observations only. No orders or simulated fills. Profitability unverified.</p>
      {!enabled&&<p role="status">Adaptive preview is not enabled. Recorded observations remain available.</p>}
      {reason&&<p role="alert">Adaptive preview configuration unavailable.</p>}
      {enabled&&!snapshot&&!reason&&<p role="status">Adaptive preview awaiting scanner data.</p>}
      {history.isError&&<p role="alert">Adaptive history unavailable. Only current scoped observations can be displayed.</p>}
      {history.isPending&&open&&visible.length===0&&<p role="status">Loading adaptive signals…</p>}
      {saved&&visible.length===0&&<p role="status">No adaptive signals recorded for {day}.</p>}
      {saved&&<p className="apx-muted">{saved.total} recorded · {live.size} currently observed</p>}
      <div className="apx-list">{visible.map(row=>{
        const observed=live.has(row.signal_id);
        const quote=currentSession?options?.[String(row.token)]:undefined;
        const stock=currentSession?stocks?.[row.underlying]:undefined;
        const liveLtp=price(quote?.ltp),liveBid=price(quote?.bid);
        const recordedLtp=price(row.last_observed_option_ltp)??price(row.option_ltp);
        const recordedBid=price(row.option_bid);
        const value=liveLtp??liveBid??recordedLtp??recordedBid;
        const label=liveLtp?'Option LTP':liveBid?'Option bid':recordedLtp?'Recorded LTP':'Recorded bid';
        const delta=value&&price(row.entry)?Number(value)-Number(row.entry):null;
        const stockLtp=price(stock?.ltp);
        return <article key={row.signal_id} className="apx-card" aria-label={'Adaptive '+row.symbol}>
          <div className="apx-card-top"><strong>{row.underlying} {row.strike} <span className="apx-side" data-side={row.side}>{row.side}</span></strong>
            <time className="apx-signal-time">{stamp(row.timestamp_ms)} IST</time></div>
          <dl className="apx-option-hero">
            <div className="apx-entry-anchor" data-kind="entry"><dt>Entry</dt><dd>{row.entry}</dd></div>
            <div className="apx-hero-primary"><dt>{label}</dt><dd>{value??'—'} {delta!==null&&Number.isFinite(delta)&&<span className="apx-entry-delta">{delta>0?'+':''}{delta.toFixed(2)} pts</span>}</dd></div>
            <div className="apx-stock-ltp"><dt>{stockLtp?'Stock LTP':'Stock at signal'}</dt><dd>{stockLtp??row.spot_at_signal}</dd></div>
          </dl>
          <p className="apx-quote-note">{observed?'Observing':row.outcome_state==='OBSERVING'?'Observation unconfirmed':stateLabels[row.outcome_state]??row.outcome_state}</p>
          <details className="apx-signal-details"><summary>Details</summary>
            <dl className="apx-fields">
              <div className="apx-field"><dt>Initial SL</dt><dd>{row.stop}</dd></div>
              <div className="apx-field"><dt>Protective SL</dt><dd>{row.active_stop}</dd></div>
              <div className="apx-field"><dt>Net target reference</dt><dd>{row.target}</dd></div>
              <div className="apx-field"><dt>Target observed</dt><dd>{row.target_reached?'Yes':'Not observed'}</dd></div>
              <div className="apx-field"><dt>Expiry</dt><dd>{row.expiry}</dd></div>
              <div className="apx-field"><dt>Last observation</dt><dd>{stamp(row.last_quote_ms)} IST</dd></div>
              {finite(row.exit_reference)&&<div className="apx-field"><dt>Observed exit bid</dt><dd>{row.exit_reference}</dd></div>}
              {finite(row.net_points)&&<div className="apx-field"><dt>Net quote-reference points</dt><dd>{row.net_points}</dd></div>}
              {row.coverage_end_reason&&<div className="apx-field"><dt>Coverage reason</dt><dd>{row.coverage_end_reason.replaceAll('_',' ')}</dd></div>}
            </dl>
          </details>
        </article>;
      })}</div>
      {saved&&(offset>0||offset+PAGE<saved.total)&&<div className="apx-pagination">
        <button type="button" disabled={offset===0} onClick={()=>setOffset(Math.max(0,offset-PAGE))}>Previous adaptive page</button>
        <button type="button" disabled={offset+PAGE>=saved.total} onClick={()=>setOffset(offset+PAGE)}>Next adaptive page</button>
      </div>}
    </div>
  </details>;
}
