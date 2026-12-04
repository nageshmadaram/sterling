import {useRef,useState} from 'react';
import {api} from '../../utils/api';
import type {ReplayScope} from './PcrReplay';
import {explicitNumber,type ReplayIndexRow} from './pcrReplaySelection';
import {PcrLifecycle} from './PcrLifecycle';

const base='/api/v1/kite/research-workspace/pcr';
export const strikeFields=[
  ['lots','Lots per leg',1,20,true],
  ['cost_rupees','Additional round-trip cost (₹)',0,1e9,false],
  ['target_rupees','Net target (₹)',.000001,1e9,false],
  ['loss_budget','Full-debit loss budget (₹)',.000001,1e9,false],
  ['max_spread_points','Maximum combined spread (points)',.000001,1e9,false],
  ['annual_rate','Assumed annual rate (decimal)',-.1,.5,false],
  ['max_skew_ms','Maximum source-time skew (ms)',1,30000,true],
  ['up_bps','Upward forward shock (bps)',.000001,5000,false],
  ['down_bps','Downward forward shock (bps)',-5000,-.000001,false],
  ['iv_shift_pp','IV shock (percentage points)',-100,100,false],
] as const;
export const continuationFields=[
  ['min_spot_bps','Minimum spot move (bps)',.000001,1000,false],
  ['min_imbalance','Minimum OI imbalance',0,1,false],
] as const;
type Mode='call'|'put'|'dual'|'continuation';
type Index={account_id:string;underlying:string;exchange:string;chain:ReplayIndexRow[];curve:ReplayIndexRow[];chain_truncated:boolean;curve_truncated:boolean};
type Req={account_id:string;underlying:string;exchange:string;chain_id:string;curve_id:string;expiry:string;mode:Mode;prior_chain_ids?:string[];expiry_ms:number;scenario_ms:number}&Record<string,unknown>;
type Row={strike:number;status:'candidate'|'wait';reason:string|null;qualified:false;entry_debit?:number;entry_debit_cap?:number;full_loss_reference?:number;planning_worst_net_pnl?:number;scenario_return_on_debit?:number;max_single_leg_price?:number|null};
type Comparison={version:string;qualified:false;mode:string;scope:{underlying:string;exchange:string;expiry:string};rows:Row[];returned_strikes:number;candidate_count:number;scenario_ranked_strikes:number[];aligned_context:{basis:number;future:number;chain_spot:number;receipt_causality_verified:false};verified_forward:false;verified_rate:false;verified_expiry_cutoff:false;performance_verified:false;atomic_fill_assumed:false};
type Gated={version:string;qualified:false;status:'candidate'|'wait';reason:string|null;atm_baseline:{strike:number;side:'call'|'put'|null;challenger_candidate:boolean;qualified:false};comparison:Comparison|null;rows:{strike:number;status:'candidate'|'wait';reason:string|null;premium_confirmation:boolean}[];eligible_ranked_strikes:number[];selected_strike:number|null;performance_verified:false;receipt_causality_verified:false;market_wide:false};
type Reply={account_id:string;underlying:string;exchange:string;chain_id:string;curve_id:string;expiry:string;prior_chain_ids?:string[];rules:Record<string,number>;result:Comparison|Gated};
const finite=(n:unknown):n is number=>typeof n==='number'&&Number.isFinite(n);
const positive=(n:unknown):n is number=>finite(n)&&n>0;
const reason=(n:unknown)=>n===null||typeof n==='string';
const id=(s:unknown)=>typeof s==='string'&&/^[a-f0-9]{64}$/.test(s);
const stamp=(s:unknown)=>finite(s)&&Number.isSafeInteger(s)&&s>0&&s<=4102444800000;
const money=(x:unknown)=>finite(x)?x.toLocaleString('en-IN',{style:'currency',currency:'INR'}):'Unavailable';
const time=(x:number)=>new Date(x).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'});
export function istInstant(value:string):number|null{
  if(!/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(value))return null;
  const ms=Date.parse(value+':00+05:30');
  return stamp(ms)&&new Date(ms+19800000).toISOString().slice(0,16)===value?ms:null;
}
function validRows(rows:ReplayIndexRow[]){
  return Array.isArray(rows)&&rows.length<=200&&rows.every(r=>r&&id(r.id)&&stamp(r.asof_ms))&&new Set(rows.map(r=>r.id)).size===rows.length;
}
function validComparison(c:Comparison,req:Req,mode:string){
  return Boolean(c&&c.version==='pcr-archive-strike-comparison-v1'&&c.qualified===false&&c.mode===mode&&
    c.scope?.underlying===req.underlying&&c.scope?.exchange===req.exchange&&c.scope?.expiry===req.expiry&&
    c.verified_forward===false&&c.verified_rate===false&&c.verified_expiry_cutoff===false&&c.performance_verified===false&&c.atomic_fill_assumed===false&&
    c.aligned_context?.receipt_causality_verified===false&&[c.aligned_context.basis,c.aligned_context.future,c.aligned_context.chain_spot].every(finite)&&
    Array.isArray(c.rows)&&c.rows.length>=1&&c.rows.length<=200&&c.returned_strikes===c.rows.length&&
    c.rows.every(r=>r&&positive(r.strike)&&r.qualified===false&&['wait','candidate'].includes(r.status)&&reason(r.reason)&&
      (r.status==='wait'||[r.entry_debit,r.entry_debit_cap,r.full_loss_reference].every(positive)&&[r.planning_worst_net_pnl,r.scenario_return_on_debit].every(finite)))&&
    new Set(c.rows.map(r=>r.strike)).size===c.rows.length&&Array.isArray(c.scenario_ranked_strikes)&&
    c.candidate_count===c.rows.filter(r=>r.status==='candidate').length&&c.scenario_ranked_strikes.length===c.candidate_count&&
    new Set(c.scenario_ranked_strikes).size===c.candidate_count&&c.scenario_ranked_strikes.every(k=>c.rows.some(r=>r.strike===k&&r.status==='candidate')));
}
export function validReply(x:Reply,req:Req):boolean{
  if(!x||x.account_id!==req.account_id||x.underlying!==req.underlying||x.exchange!==req.exchange||
      x.chain_id!==req.chain_id||x.curve_id!==req.curve_id||x.expiry!==req.expiry||!x.rules||
      ![...strikeFields,...(req.mode==='continuation'?continuationFields:[])].every(f=>x.rules[f[0]]===req[f[0]])||
      x.rules.expiry_ms!==req.expiry_ms||x.rules.scenario_ms!==req.scenario_ms)return false;
  if(req.mode!=='continuation')return validComparison(x.result as Comparison,req,req.mode);
  const g=x.result as Gated;
  if(!Array.isArray(x.prior_chain_ids)||x.prior_chain_ids.length!==2||!x.prior_chain_ids.every((v,i)=>v===req.prior_chain_ids?.[i])||
      !g||g.version!=='pcr-continuation-strike-selection-v1'||g.qualified!==false||g.performance_verified!==false||
      g.receipt_causality_verified!==false||g.market_wide!==false||!['candidate','wait'].includes(g.status)||!reason(g.reason)||
      !g.atm_baseline||g.atm_baseline.qualified!==false||!positive(g.atm_baseline.strike)||
      typeof g.atm_baseline.challenger_candidate!=='boolean'||![null,'call','put'].includes(g.atm_baseline.side)||
      !Array.isArray(g.rows)||!Array.isArray(g.eligible_ranked_strikes))return false;
  if(!g.atm_baseline.challenger_candidate)return g.status==='wait'&&g.comparison===null&&g.selected_strike===null&&g.rows.length===0&&g.eligible_ranked_strikes.length===0;
  if(!g.comparison||!validComparison(g.comparison,req,g.atm_baseline.side??'')||g.rows.length!==g.comparison.rows.length||
      new Set(g.rows.map(r=>r.strike)).size!==g.rows.length||!g.rows.every(r=>r&&positive(r.strike)&&reason(r.reason)&&
        typeof r.premium_confirmation==='boolean'&&['candidate','wait'].includes(r.status)&&
        g.comparison!.rows.some(c=>c.strike===r.strike&&(r.status==='wait'||c.status==='candidate'&&r.premium_confirmation))))return false;
  const ranked=g.comparison.scenario_ranked_strikes.filter(k=>g.rows.some(r=>r.strike===k&&r.status==='candidate'));
  return ranked.length===g.eligible_ranked_strikes.length&&ranked.every((k,i)=>k===g.eligible_ranked_strikes[i])&&
    g.selected_strike===(ranked[0]??null)&&g.status===(ranked.length?'candidate':'wait');
}

export function PcrStrikeComparison({scope}:{scope:ReplayScope}){
  const [index,setIndex]=useState<Index|null>(null),[mode,setMode]=useState<Mode>('call');
  const [chain,setChain]=useState(''),[curve,setCurve]=useState('');
  const [expiry,setExpiry]=useState(''),[cutoff,setCutoff]=useState(''),[scenario,setScenario]=useState('');
  const [values,setValues]=useState<Record<string,string>>({});
  const [reply,setReply]=useState<Reply|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const lock=useRef(false);
  const activeFields=mode==='continuation'?[...strikeFields,...continuationFields]:strikeFields;
  const params=Object.fromEntries(activeFields.map(([key,,min,max,integer])=>[key,explicitNumber(values[key]??'',min,max,integer)]));
  const expiryMs=istInstant(cutoff),scenarioMs=istInstant(scenario);
  const i=index?.chain.findIndex(r=>r.id===chain)??-1;
  const prior=mode==='continuation'&&i>=2?index!.chain.slice(i-2,i):[];
  const chronology=mode!=='continuation'||prior.length===2&&prior[0].asof_ms<prior[1].asof_ms&&prior[1].asof_ms<index!.chain[i].asof_ms;
  const valid=i>=0&&index?.curve.some(r=>r.id===curve)&&chronology&&expiryMs!==null&&scenarioMs!==null&&scenarioMs<expiryMs&&
    expiry===cutoff.slice(0,10)&&activeFields.every(f=>params[f[0]]!==null);
  function clear(){setReply(null);setError('');}
  async function load(){
    if(lock.current)return;lock.current=true;setBusy(true);clear();setIndex(null);setChain('');setCurve('');
    try{
      const x=await api.get<Index>(base+'/comparison-index?'+new URLSearchParams({account_id:scope.account,underlying:scope.underlying,exchange:scope.venue}));
      if(x.account_id!==scope.account||x.underlying!==scope.underlying||x.exchange!==scope.venue||
        !validRows(x.chain)||!validRows(x.curve)||typeof x.chain_truncated!=='boolean'||typeof x.curve_truncated!=='boolean')
        throw new Error('Archive index scope or coverage not verified');
      setIndex(x);
    }catch(e){setError(e instanceof Error?e.message:'Comparison archive unavailable');}
    finally{lock.current=false;setBusy(false);}
  }
  async function run(){
    if(lock.current||!valid||expiryMs===null||scenarioMs===null)return;
    const req:Req={account_id:scope.account,underlying:scope.underlying,exchange:scope.venue,chain_id:chain,curve_id:curve,
      expiry,mode,expiry_ms:expiryMs,scenario_ms:scenarioMs,...params,...(mode==='continuation'?{prior_chain_ids:prior.map(r=>r.id)}:{})};
    lock.current=true;setBusy(true);clear();
    try{
      const x=await api.post<Reply>(base+(mode==='continuation'?'/continuation-selection':'/strike-comparison'),req);
      if(!validReply(x,req))throw new Error('Comparison response scope or data not verified');
      setReply(x);
    }catch(e){setError(e instanceof Error?e.message:'Comparison unavailable');}
    finally{lock.current=false;setBusy(false);}
  }
  const gated=reply?.result.version==='pcr-continuation-strike-selection-v1'?reply.result as Gated:null;
  const comparison=gated?gated.comparison:reply?.result as Comparison|undefined;
  return <section className="pcr-coverage" aria-label="PCR strike comparison">
    <h3>Comparative strike research</h3>
    <p>Archived same-expiry futures LTP proxy, not a verified forward. All assumptions are explicit. No live quote, entry authorization or empirical return estimate.</p>
    <button type="button" disabled={busy} onClick={()=>void load()}>Load chain and futures archive index</button>
    {index&&<><p>{index.chain.length} chain captures · {index.curve.length} futures curves. {index.chain_truncated||index.curve_truncated?'Latest 200 per kind only.':''}</p>
      {(!index.chain.length||!index.curve.length)&&<p>Save both a broker chain and futures curve in the research workspace before comparison.</p>}
      <form onSubmit={e=>{e.preventDefault();void run();}}><fieldset disabled={busy} className="pcr-replay-form">
        <label>Research mode<select value={mode} onChange={e=>{setMode(e.target.value as Mode);clear();}}><option value="call">CE economics</option><option value="put">PE economics</option><option value="dual">Equal-unit pair economics</option><option value="continuation">PCR-gated continuation</option></select></label>
        <label>Decision chain<select value={chain} onChange={e=>{setChain(e.target.value);clear();}}><option value="">Select chain</option>{index.chain.map(r=><option key={r.id} value={r.id}>{time(r.asof_ms)} · {r.id.slice(0,8)}</option>)}</select></label>
        <label>Futures curve<select value={curve} onChange={e=>{setCurve(e.target.value);clear();}}><option value="">Select curve</option>{index.curve.map(r=><option key={r.id} value={r.id}>{time(r.asof_ms)} · {r.id.slice(0,8)}</option>)}</select></label>
        {mode==='continuation'&&<p>{chronology?'Two immediately preceding chain captures included.':'Three ordered chain captures required.'} Original ATM baseline is retained.</p>}
        <label>Exact expiry<input type="date" required value={expiry} onChange={e=>{setExpiry(e.target.value);clear();}}/></label>
        <label>Assumed expiry cutoff (IST)<input type="datetime-local" required value={cutoff} onChange={e=>{setCutoff(e.target.value);clear();}}/></label>
        <label>Scenario time (IST)<input type="datetime-local" required value={scenario} onChange={e=>{setScenario(e.target.value);clear();}}/></label>
        {activeFields.map(([key,label,min,max,integer])=><label key={key}>{label}<input required type="number" min={min} max={max} step={integer?'1':'any'} value={values[key]??''} onChange={e=>{setValues(v=>({...v,[key]:e.target.value}));clear();}}/></label>)}
        <button type="submit" disabled={!valid||busy}>Compare archived strikes</button>
      </fieldset></form></>}
    {error&&<p role="alert">{error}</p>}
    {reply&&<div aria-live="polite"><h4>Unqualified research result</h4>
      {gated&&<p>ATM baseline {gated.atm_baseline.strike} {gated.atm_baseline.side??''} · PCR gate {gated.atm_baseline.challenger_candidate?'passed':'failed'} · Selected strike {gated.selected_strike??'None'}{gated.reason?' · '+gated.reason:''}</p>}
      {comparison&&<><p>Observed futures proxy {money(comparison.aligned_context.future)} · Basis {money(comparison.aligned_context.basis)} · {comparison.returned_strikes} returned strikes · {gated?gated.eligible_ranked_strikes.length:comparison.candidate_count} candidates.</p>
        <div className="pcr-coverage-scroll"><table><caption>Scenario economics, not realized P&amp;L</caption><thead><tr><th>Strike</th><th>Decision</th><th>Debit</th><th>Debit cap</th><th>Worst planning P&amp;L</th><th>Reason</th></tr></thead>
        <tbody>{comparison.rows.map(r=>{const g=gated?.rows.find(x=>x.strike===r.strike);return <tr key={r.strike}><th scope="row">{r.strike}</th><td>{g?.status??r.status}</td><td>{money(r.entry_debit)}</td><td>{money(r.entry_debit_cap)}</td><td>{money(r.planning_worst_net_pnl)}</td><td>{g?g.reason??'—':r.reason??'—'}</td></tr>;})}</tbody></table></div>
        <p>Conditional ranking: {(gated?.eligible_ranked_strikes??comparison.scenario_ranked_strikes).join(', ')||'None'}.</p></>}
      {gated?.status==='candidate'&&index&&<PcrLifecycle request={{...reply.rules,account_id:reply.account_id,
        underlying:reply.underlying,exchange:reply.exchange,chain_id:reply.chain_id,curve_id:reply.curve_id,
        prior_chain_ids:reply.prior_chain_ids,expiry:reply.expiry,mode:'continuation'}} decision={gated} rows={index.chain}/>}
      <details><summary>Recorded inputs and archive identities</summary><pre>{JSON.stringify({rules:reply.rules,chain:reply.chain_id,prior:reply.prior_chain_ids,curve:reply.curve_id},null,2)}</pre></details>
    </div>}
  </section>;
}
