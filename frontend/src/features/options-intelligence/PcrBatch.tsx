import {useRef,useState} from 'react';
import {api} from '../../utils/api';
import {explicitNumber} from './pcrReplaySelection';
import type {ReplayScope} from './PcrReplay';

const endpoint='/api/v1/kite/research-workspace/pcr/continuation-batch';
export const batchFields=[
  {key:'window_size',label:'Captures per window',min:5,max:20,integer:true},
  {key:'min_spot_bps',label:'Minimum spot move (bps)',min:.000001,max:1000},
  {key:'min_imbalance',label:'Minimum OI imbalance (0–1)',min:0,max:1},
  {key:'lots',label:'Lots per leg',min:1,max:20,integer:true},
  {key:'cost_rupees',label:'Additional round-trip cost (₹)',min:0,max:1e12},
  {key:'target_rupees',label:'Net target (₹)',min:.000001,max:1e12},
  {key:'stop_rupees',label:'Net stop loss (₹)',min:.000001,max:1e12},
  {key:'max_gap_ms',label:'Maximum observation gap (ms)',min:1,max:180000,integer:true},
  {key:'min_delay_ms',label:'Minimum entry delay (ms)',min:1,max:180000,integer:true},
  {key:'max_entry_delay_ms',label:'Maximum entry delay (ms)',min:1,max:180000,integer:true},
] as const;
type NumberKey=typeof batchFields[number]['key'];
type Rules=Record<NumberKey,number>&{expiry:string};
export type BatchRequest=Rules&{account_id:string;underlying:string;exchange:'NFO'|'BFO';from_date:string;to_date:string};
type Arm={candidates:number;completed:number;incomplete:number;wins:number;losses:number;breakeven:number;observed_net_pnl:number|null;observed_mean_pnl:number|null;observed_win_rate:number|null;observed_profit_factor:number|null;all_candidate_net_pnl:number|null};
type Window={session:string;first_ms:number;last_ms:number;baseline:boolean|null;challenger:boolean|null;status:'completed'|'incomplete'|'no_candidate'|'context_rejected';reason:string|null;net_pnl:number|null;side:'call'|'put'|null;strike:number|null};
type Session={date:string;captures:number;windows:number;unused_tail_captures:number};
export type BatchReply={account_id:string;underlying:string;exchange:string;from_date:string;to_date:string;rules:Rules;snapshot_ids:string[];calendar_policy:string;limitations:string[];result:{version:string;qualified:false;captures:number;unused_tail_captures:number;context_rejected:number;no_candidate:number;baseline:Arm;challenger:Arm;windows:Window[];sessions:Session[];matched_observed_delta:number|null;matched_completed_windows:number;complete_comparison:boolean}};

export const dateMs=(s:string)=>{
  if(!/^\d{4}-\d\d-\d\d$/.test(s))return null;
  const ms=Date.parse(s+'T00:00:00Z');
  return Number.isFinite(ms)&&new Date(ms).toISOString().slice(0,10)===s?ms:null;
};
const count=(v:unknown):v is number=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0&&v<=120;
const nullableNumber=(v:unknown):v is number|null=>v===null||(typeof v==='number'&&Number.isFinite(v));
const money=(v:number|null)=>v===null?'Unavailable':v.toLocaleString('en-IN',{style:'currency',currency:'INR'});
const percent=(v:number|null)=>v===null?'Unavailable':(100*v).toFixed(1)+'%';
const metric=(v:number|null)=>v===null?'Unavailable':v.toFixed(2);
const time=(ms:number)=>new Date(ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'});
const flag=(v:boolean|null)=>v===null?'Unavailable':v?'Candidate':'No candidate';

function armValid(a:Arm|undefined):a is Arm{
  return Boolean(a&&[a.candidates,a.completed,a.incomplete,a.wins,a.losses,a.breakeven].every(count)&&
    a.completed+a.incomplete===a.candidates&&a.wins+a.losses+a.breakeven===a.completed&&
    [a.observed_net_pnl,a.observed_mean_pnl,a.observed_win_rate,a.observed_profit_factor,a.all_candidate_net_pnl].every(nullableNumber));
}
export function validBatchReply(x:BatchReply,req:BatchRequest):boolean{
  const r=x?.result;
  return Boolean(x&&x.account_id===req.account_id&&x.underlying===req.underlying&&x.exchange===req.exchange&&
    x.from_date===req.from_date&&x.to_date===req.to_date&&x.rules&&x.rules.expiry===req.expiry&&
    batchFields.every(f=>x.rules[f.key]===req[f.key])&&typeof x.calendar_policy==='string'&&
    Array.isArray(x.limitations)&&x.limitations.every(v=>typeof v==='string')&&
    r&&r.version==='pcr-continuation-batch-v1'&&r.qualified===false&&count(r.captures)&&
    Array.isArray(x.snapshot_ids)&&x.snapshot_ids.length===r.captures&&new Set(x.snapshot_ids).size===r.captures&&
    x.snapshot_ids.every(id=>typeof id==='string'&&/^[a-f0-9]{64}$/.test(id))&&
    [r.unused_tail_captures,r.context_rejected,r.no_candidate,r.matched_completed_windows].every(count)&&
    nullableNumber(r.matched_observed_delta)&&typeof r.complete_comparison==='boolean'&&
    armValid(r.baseline)&&armValid(r.challenger)&&Array.isArray(r.windows)&&r.windows.length<=24&&
    r.windows.every(w=>w&&typeof w.session==='string'&&Number.isSafeInteger(w.first_ms)&&Number.isSafeInteger(w.last_ms)&&
      w.first_ms>0&&w.last_ms>=w.first_ms&&w.last_ms<4102444800000&&
      [true,false,null].includes(w.baseline)&&[true,false,null].includes(w.challenger)&&
      ['completed','incomplete','no_candidate','context_rejected'].includes(w.status)&&
      (w.reason===null||typeof w.reason==='string')&&nullableNumber(w.net_pnl)&&
      (w.status==='completed'?w.net_pnl!==null:w.net_pnl===null))&&
    Array.isArray(r.sessions)&&r.sessions.length<=31&&r.sessions.every(s=>s&&typeof s.date==='string'&&
      [s.captures,s.windows,s.unused_tail_captures].every(count))&&
    r.windows.length*req.window_size+r.unused_tail_captures===r.captures&&
    r.sessions.reduce((sum,s)=>sum+s.captures,0)===r.captures);
}

export function PcrBatch({scope}:{scope:ReplayScope}){
  const [from,setFrom]=useState(''),[to,setTo]=useState(''),[expiry,setExpiry]=useState('');
  const [values,setValues]=useState<Partial<Record<NumberKey,string>>>({});
  const [result,setResult]=useState<BatchReply|null>(null),[error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const lock=useRef(false);
  const start=dateMs(from),end=dateMs(to),expiration=dateMs(expiry);
  const params=Object.fromEntries(batchFields.map(f=>[f.key,explicitNumber(values[f.key]??'',f.min,f.max,'integer' in f&&f.integer)]));
  const dateValid=start!==null&&end!==null&&expiration!==null&&end>=start&&end-start<=30*86400000&&end<=expiration;
  const valid=dateValid&&batchFields.every(f=>params[f.key]!==null)&&
    Number(params.min_delay_ms)<=Number(params.max_entry_delay_ms)&&Number(params.max_entry_delay_ms)<=Number(params.max_gap_ms);
  function clear(){setResult(null);setError('');}
  async function run(){
    if(lock.current||!valid)return;
    const request:BatchRequest={account_id:scope.account,underlying:scope.underlying,exchange:scope.venue,from_date:from,to_date:to,expiry,...params as Record<NumberKey,number>};
    lock.current=true;setBusy(true);clear();
    try{
      const x=await api.post<BatchReply>(endpoint,request);
      if(!validBatchReply(x,request))throw new Error('Batch result scope, rules or coverage could not be verified');
      setResult(x);
    }catch(e){setError(e instanceof Error?e.message:'Batch unavailable');}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="pcr-coverage" aria-label="PCR chronological batch">
    <h3>Chronological batch comparison</h3>
    <p>Price-only baseline vs PCR challenger. All saved captures in the selected account, underlying, venue and dates; no individual capture selection. Maximum 31 days and 120 captures. This is research, not an automated trading backtest.</p>
    <form onSubmit={e=>{e.preventDefault();void run();}}><fieldset disabled={busy} className="pcr-replay-form">
      <label>From date<input required type="date" value={from} onChange={e=>{setFrom(e.target.value);clear();}}/></label>
      <label>To date<input required type="date" value={to} onChange={e=>{setTo(e.target.value);clear();}}/></label>
      <label>Batch expiry<input required type="date" value={expiry} onChange={e=>{setExpiry(e.target.value);clear();}}/></label>
      {batchFields.map(f=><label key={f.key}>{f.label}<input required type="number" min={f.min} max={f.max} step={'integer' in f?'1':'any'} value={values[f.key]??''} onChange={e=>{setValues(p=>({...p,[f.key]:e.target.value}));clear();}}/></label>)}
      <p>Enter every assumption explicitly. Zero additional cost is an assumption, not verified zero fees. Date range and thresholds are not optimized or independently validated.</p>
      <button type="submit" disabled={!valid||busy}>{busy?'Evaluating…':'Run chronological batch'}</button>
    </fieldset></form>
    {error&&<p role="alert">{error}</p>}
    {result&&<div aria-live="polite">
      <h4>Batch results — unqualified research</h4>
      <p>{result.from_date} to {result.to_date} · {result.result.captures} saved captures · {result.result.windows.length} full windows · {result.result.unused_tail_captures} unused tail captures · {result.result.context_rejected} rejected contexts · {result.result.no_candidate} no-candidate windows.</p>
      {result.result.captures===0&&<p>No saved observations in this range. No outcome can be estimated.</p>}
      <div className="pcr-coverage-scroll"><table><caption>Observed complete-case results only</caption><thead><tr><th>Metric</th><th>Price-only</th><th>PCR challenger</th></tr></thead><tbody>
        {([
          ['Candidates','candidates',String],['Completed','completed',String],['Censored / incomplete','incomplete',String],
          ['Wins','wins',String],['Losses','losses',String],['Break-even','breakeven',String],
          ['Observed net P&L','observed_net_pnl',money],['Observed mean P&L','observed_mean_pnl',money],
          ['Observed win rate','observed_win_rate',percent],['Observed profit factor','observed_profit_factor',metric],
          ['All-candidate net P&L','all_candidate_net_pnl',money],
        ] as [string,keyof Arm,(v:number|null)=>string][]).map(([name,key,format])=><tr key={key}><th scope="row">{name}</th><td>{format(result.result.baseline[key])}</td><td>{format(result.result.challenger[key])}</td></tr>)}
      </tbody></table></div>
      <p>Matched observed delta: {money(result.result.matched_observed_delta)} across {result.result.matched_completed_windows} completed windows. Coverage: {result.result.complete_comparison?'Complete for selected saved windows':'Incomplete; unknown outcomes are not imputed'}.</p>
      <details><summary>Session coverage ({result.result.sessions.length})</summary>{result.result.sessions.map(s=><p key={s.date}>{s.date}: {s.captures} captures, {s.windows} windows, {s.unused_tail_captures} unused</p>)}</details>
      <details><summary>Window audit ({result.result.windows.length})</summary>{result.result.windows.map((w,i)=><p key={i}>{time(w.first_ms)} – {time(w.last_ms)} IST · {w.status.replaceAll('_',' ')} · baseline {flag(w.baseline)} · PCR {flag(w.challenger)} · {money(w.net_pnl)}{w.reason?' · '+w.reason:''}</p>)}</details>
      <details><summary>Exact recorded inputs and capture IDs</summary><p>Calendar: {result.calendar_policy}</p><pre>{JSON.stringify(result.rules,null,2)}</pre>{result.snapshot_ids.map(id=><p key={id}>{id}</p>)}</details>
      {result.limitations.map((s,i)=><p key={i}>{s}</p>)}
    </div>}
  </section>;
}
