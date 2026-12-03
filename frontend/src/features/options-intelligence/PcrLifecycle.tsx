import {useRef,useState} from 'react';
import {api} from '../../utils/api';
import {explicitNumber,type ReplayIndexRow} from './pcrReplaySelection';

const fields=[
 ['min_entry_delay_ms','Minimum entry delay (ms)',1,180000,true],
 ['max_entry_delay_ms','Maximum entry delay (ms)',1,180000,true],
 ['max_gap_ms','Maximum quote gap (ms)',1,180000,true],
 ['max_hold_ms','Maximum holding duration (ms)',1,600000,true],
 ['stop_rupees','Net stop (₹)',.000001,1e9,false],
 ['trail_activation_rupees','Trailing activation (₹)',.000001,1e9,false],
 ['trail_distance_rupees','Trailing distance (₹)',.000001,1e9,false],
] as const;
type Card={underlying:string;exchange:string;expiry:string;strike:number;side:'call'|'put';symbol:string;quantity:number;
 signal_ms:number;quote_ms:number;spot_at_signal:number;spot_at_last_observation:number;ltp:number|null;bid:number;ask:number;
 entry_reference:number;max_entry:number;entry_vwap:number|null;exit_vwap:number|null;cost_rupees:number;
 stop_reference:number|null;target_reference:number|null;trail_reference:number|null};
export type LifecycleResult={version:string;qualified:false;live_entry_authorized:false;receipt_causality_verified:false;performance_verified:false;
 decision:unknown;setup_state:'INVALIDATED'|'MISSED'|'RESEARCH_CANDIDATE';sampled_state:'not_entered'|'incomplete'|'sampled_closed';
 reason:string;events:{state:string;source_ms:number;reason:string}[];card:Card|null;actual_net_pnl:null;
 sampled_net_pnl:number|null;last_mark_net_pnl:number|null;mfe_rupees:number|null;mae_rupees:number|null;
 entry_ms:number|null;exit_ms:number|null;entry_debit:number|null;exit_credit:number|null};
export type LifecycleReply={account_id:string;underlying:string;exchange:string;request:Record<string,unknown>;later_snapshot_ids:string[];result:LifecycleResult};
const finite=(n:unknown):n is number=>typeof n==='number'&&Number.isFinite(n);
const positive=(n:unknown):n is number=>finite(n)&&n>0;
const nullable=(n:unknown)=>n===null||finite(n);
const stamp=(n:unknown):n is number=>positive(n)&&Number.isSafeInteger(n)&&n<=4102444800000;
const id=(n:unknown)=>typeof n==='string'&&/^[a-f0-9]{64}$/.test(n);
const price=(v:number|null)=>v===null?'Unavailable':v.toLocaleString('en-IN',{maximumFractionDigits:2,minimumFractionDigits:2});
const money=(v:number|null)=>v===null?'Unavailable':'₹'+price(v);
const time=(ms:number)=>new Date(ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'});
const date=(ms:number)=>new Date(ms+19800000).toISOString().slice(0,10);
function canonical(v:unknown):string{
  if(Array.isArray(v))return '['+v.map(canonical).join(',')+']';
  if(v!==null&&typeof v==='object')return '{'+Object.entries(v).sort(([a],[b])=>a.localeCompare(b)).map(([k,x])=>JSON.stringify(k)+':'+canonical(x)).join(',')+'}';
  return JSON.stringify(v)??'undefined';
}
export function validLifecycle(x:LifecycleReply,req:Record<string,unknown>,decision:unknown,expectedIds:string[]){
  try{
    const r=x.result,c=r.card;
    if(x.account_id!==req.account_id||x.underlying!==req.underlying||x.exchange!==req.exchange||
      canonical(x.request)!==canonical(req)||!Array.isArray(x.later_snapshot_ids)||
      x.later_snapshot_ids.length!==expectedIds.length||!x.later_snapshot_ids.every((v,i)=>id(v)&&v===expectedIds[i])||
      r.version!=='pcr-continuation-lifecycle-v1'||r.qualified!==false||r.live_entry_authorized!==false||
      r.receipt_causality_verified!==false||r.performance_verified!==false||r.actual_net_pnl!==null||
      canonical(r.decision)!==canonical(decision)||!['INVALIDATED','MISSED','RESEARCH_CANDIDATE'].includes(r.setup_state)||
      !['not_entered','incomplete','sampled_closed'].includes(r.sampled_state)||typeof r.reason!=='string'||
      ![r.sampled_net_pnl,r.last_mark_net_pnl,r.mfe_rupees,r.mae_rupees,r.entry_debit,r.exit_credit].every(nullable)||
      ![r.entry_ms,r.exit_ms].every(v=>v===null||stamp(v))||
      !Array.isArray(r.events)||!r.events.every((e,i)=>e&&typeof e.state==='string'&&typeof e.reason==='string'&&stamp(e.source_ms)&&(!i||e.source_ms>=r.events[i-1].source_ms)))return false;
    if(r.sampled_state==='sampled_closed'){
      if(!finite(r.sampled_net_pnl)||!stamp(r.entry_ms)||!stamp(r.exit_ms)||r.exit_ms<=r.entry_ms||!positive(r.entry_debit)||!positive(r.exit_credit))return false;
    }else if(r.sampled_net_pnl!==null||r.exit_ms!==null||r.exit_credit!==null)return false;
    if(!c)return r.sampled_state==='not_entered'&&r.setup_state==='INVALIDATED'&&r.entry_ms===null;
    return c.underlying===req.underlying&&c.exchange===req.exchange&&c.expiry===req.expiry&&
      typeof c.symbol==='string'&&c.symbol.length>0&&['call','put'].includes(c.side)&&
      [c.strike,c.quantity,c.spot_at_signal,c.spot_at_last_observation,c.bid,c.ask,c.entry_reference,c.max_entry].every(positive)&&
      Number.isSafeInteger(c.quantity)&&c.bid<=c.ask&&stamp(c.signal_ms)&&stamp(c.quote_ms)&&
      [c.ltp,c.entry_vwap,c.exit_vwap,c.stop_reference,c.target_reference,c.trail_reference].every(v=>v===null||positive(v))&&
      finite(c.cost_rupees)&&c.cost_rupees===req.cost_rupees&&
      ((r.entry_ms===null&&c.entry_vwap===null)||(stamp(r.entry_ms)&&positive(c.entry_vwap)))&&
      (r.sampled_state==='sampled_closed'?positive(c.exit_vwap):c.exit_vwap===null);
  }catch{return false;}
}

export function PcrLifecycleCard({result,comfy=false}:{result:LifecycleResult;comfy?:boolean}){
  const c=result.card;
  if(!c)return <p role="status">WAIT · {result.reason}</p>;
  const reference=c.entry_vwap??c.entry_reference;
  const movement=c.ltp===null?null:c.ltp-reference;
  const levels=[{label:'SL',value:c.stop_reference},{label:'ENTRY',value:c.entry_vwap},{label:'T1',value:c.target_reference}]
    .filter((v):v is {label:string;value:number}=>positive(v.value));
  const low=Math.min(...levels.map(l=>l.value)),high=Math.max(...levels.map(l=>l.value));
  const x=(v:number)=>12+296*(v-low)/(high-low||1);
  return <details className={'pcr-radar-card pcr-lifecycle-card'+(comfy?' pcr-lifecycle-comfy':'')}>
    <summary>
      <div className="pcr-radar-top"><strong>{c.underlying} <small>{price(c.spot_at_last_observation)}</small></strong>
        <time dateTime={new Date(c.signal_ms).toISOString()}>{time(c.signal_ms)}</time></div>
      <div className="pcr-radar-main"><div><strong className={c.side==='call'?'pcr-radar-ce':'pcr-radar-pe'}>{c.strike} {c.side==='call'?'CE':'PE'}</strong><small>{c.expiry} · Intraday continuation</small></div>
        <div><strong>{price(c.ltp)}</strong><small>{movement===null?'Movement unavailable':(movement>=0?'+':'')+movement.toFixed(2)+' pts'}</small></div></div>
      <small>{result.setup_state} · {result.sampled_state} · Historical</small>
    </summary>
    {levels.length===3&&<div className="pcr-lifecycle-levels" aria-label="Hypothetical premium references">
      <svg className="pcr-lifecycle-track" viewBox="0 0 320 24" role="img" aria-label="Relative stop, entry and target premium levels">
        <line x1="12" y1="12" x2="308" y2="12" stroke="currentColor" strokeOpacity=".3" strokeWidth="2"/>
        {levels.map(l=>l.label==='ENTRY'?<rect key={l.label} x={x(l.value)-4} y="4" width="8" height="16" fill="currentColor"/>:
          <circle key={l.label} cx={x(l.value)} cy="12" r="4" fill="currentColor" fillOpacity=".65"/>)}
      </svg>
      {levels.map(level=><span key={level.label} data-entry={level.label==='ENTRY'}><strong>{level.label}</strong> {price(level.value)}</span>)}
    </div>}
    <p>Scenario exit references only. T2 unavailable. No stop or trailing fill guarantee.</p>
    <dl>
      <div><dt>Underlying at signal / last observation</dt><dd>{price(c.spot_at_signal)} / {price(c.spot_at_last_observation)}</dd></div>
      <div><dt>Last archived quote (IST)</dt><dd>{time(c.quote_ms)}</dd></div>
      <div><dt>Reported bid / ask</dt><dd>{price(c.bid)} / {price(c.ask)}</dd></div>
      <div><dt>Entry reference / maximum entry</dt><dd>{price(c.entry_reference)} / {price(c.max_entry)}</dd></div>
      <div><dt>Hypothetical entry / exit VWAP</dt><dd>{price(c.entry_vwap)} / {price(c.exit_vwap)}</dd></div>
      <div><dt>Quantity / assumed fees</dt><dd>{c.quantity} / {money(c.cost_rupees)}</dd></div>
      <div><dt>Sampled net P&amp;L</dt><dd>{money(result.sampled_net_pnl)}</dd></div>
      <div><dt>Actual P&amp;L</dt><dd>Unavailable</dd></div>
      <div><dt>Last sampled mark</dt><dd>{money(result.last_mark_net_pnl)}</dd></div>
      <div><dt>Observed MFE / MAE</dt><dd>{money(result.mfe_rupees)} / {money(result.mae_rupees)}</dd></div>
      <div><dt>Trailing reference</dt><dd>{price(c.trail_reference)}</dd></div>
    </dl>
    <p>{result.reason}. Source-time research only; receipt causality unverified. LTP is not an executable quote.</p>
    <ol>{result.events.map((e,i)=><li key={i}>{time(e.source_ms)} · {e.state} · {e.reason}</li>)}</ol>
  </details>;
}

export function PcrLifecycle({request,decision,rows}:{request:Record<string,unknown>;decision:unknown;rows:ReplayIndexRow[]}){
  const [values,setValues]=useState<Record<string,string>>({}),[end,setEnd]=useState(''),[mode,setMode]=useState<'target'|'trailing'>('target');
  const [structure,setStructure]=useState(true),[result,setResult]=useState<LifecycleResult|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[comfy,setComfy]=useState(false);
  const [savedId,setSavedId]=useState('');
  const lock=useRef(false);
  const start=rows.findIndex(r=>r.id===request.chain_id);
  const options=start<0?[]:rows.slice(start+1).filter(r=>r.asof_ms>rows[start].asof_ms&&date(r.asof_ms)===date(rows[start].asof_ms));
  const endRow=options.find(r=>r.id===end);
  const params=Object.fromEntries(fields.map(([k,,min,max,integer])=>[k,explicitNumber(values[k]??'',min,max,integer)]));
  const min=params.min_entry_delay_ms,max=params.max_entry_delay_ms,gap=params.max_gap_ms,activation=params.trail_activation_rupees;
  const included=endRow?options.filter(r=>r.asof_ms<=endRow.asof_ms):[];
  const valid=!!endRow&&included.length<=117&&fields.every(([k])=>params[k]!==null)&&
    min!==null&&max!==null&&gap!==null&&min<=max&&max<=gap&&activation!==null&&finite(request.target_rupees)&&activation>=request.target_rupees;
  function clear(){setResult(null);setError('');setSavedId('');}
  async function run(publish=false){
    if(lock.current||!valid||!endRow)return;
    const req:Record<string,unknown>={...request,...params,end_ms:endRow.asof_ms,exit_mode:mode,structure_exit:structure};
    lock.current=true;setBusy(true);clear();
    try{
      const saved=publish?await api.post<{id:string;account_id:string;qualified:false;live:false;reply:LifecycleReply}>('/api/v1/kite/research-workspace/pcr/opportunities/evaluate',req):null;
      if(saved&&(!id(saved.id)||saved.account_id!==req.account_id||saved.qualified!==false||saved.live!==false))throw new Error('Saved opportunity identity not verified');
      const x=saved?saved.reply:await api.post<LifecycleReply>('/api/v1/kite/research-workspace/pcr/continuation-lifecycle',req);
      if(!validLifecycle(x,req,decision,included.map(r=>r.id)))throw new Error('Lifecycle result or archive range changed; reload comparison');
      setResult(x.result);
      if(saved)setSavedId(saved.id);
    }catch(e){setError(e instanceof Error?e.message:'Lifecycle unavailable');}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="pcr-coverage" aria-label="Continuation lifecycle research">
    <h4>Historical opportunity lifecycle</h4>
    <p>Replay the selected strike with a frozen cap and explicit exits. All later saved captures through the chosen endpoint are included.</p>
    <form onSubmit={e=>{e.preventDefault();void run();}}><fieldset className="pcr-replay-form" disabled={busy}>
      <label>Last included capture<select value={end} onChange={e=>{setEnd(e.target.value);clear();}}><option value="">Select endpoint</option>{options.map(r=><option key={r.id} value={r.id}>{time(r.asof_ms)} · {r.id.slice(0,8)}</option>)}</select></label>
      {fields.map(([key,label,min,max,integer])=><label key={key}>{label}<input type="number" min={min} max={max} step={integer?'1':'any'} required value={values[key]??''} onChange={e=>{setValues(v=>({...v,[key]:e.target.value}));clear();}}/></label>)}
      <label>Exit policy<select value={mode} onChange={e=>{setMode(e.target.value==='target'?'target':'trailing');clear();}}><option value="target">Fixed net target</option><option value="trailing">Observed profit trailing</option></select></label>
      <label><input type="checkbox" checked={structure} onChange={e=>{setStructure(e.target.checked);clear();}}/>Exit on underlying structure failure</label>
      <button disabled={!valid||busy} type="submit">Evaluate opportunity lifecycle</button>
      <button disabled={!valid||busy} type="button" onClick={()=>void run(true)}>Evaluate and save historical opportunity</button>
    </fieldset></form>
    {error&&<p role="alert">{error}</p>}
    {savedId&&<p role="status">Saved historical opportunity {savedId.slice(0,12)}. Available in Signals.</p>}
    {result&&<><button type="button" aria-pressed={comfy} onClick={()=>setComfy(v=>!v)}>{comfy?'Compact':'Comfy'} view</button><PcrLifecycleCard result={result} comfy={comfy}/></>}
  </section>;
}
