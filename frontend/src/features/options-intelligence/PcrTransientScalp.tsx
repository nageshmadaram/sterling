import {useState,useRef} from 'react';
import {api} from '../../utils/api';
import {explicitNumber} from './pcrReplaySelection';
import type {ReplayScope} from './PcrReplay';

const fields=[
 ['duration_ms','Capture duration (ms)',3000,15000,true],
 ['lots','Lots',1,20,true],['round_trip_cost','Round-trip cost (₹)',0,1e9,false],
 ['target_points','Net target (points)',1,1e9,false],['loss_budget','Full-debit budget (₹)',.000001,1e9,false],
 ['scenario_exit_price','Conditional exit premium',.000001,1e9,false],['max_spread_points','Maximum spread (points)',.000001,1e9,false],
 ['max_source_lag_ms','Maximum source lag (ms)',1,10000,true],['max_gap_ms','Maximum tick gap (ms)',1,30000,true],
 ['min_entry_delay_ms','Minimum entry delay (ms)',1,30000,true],['max_entry_delay_ms','Maximum entry delay (ms)',1,60000,true],
 ['min_bid_velocity','Minimum bid velocity',.000001,1e9,false],['min_bid_acceleration','Minimum bid acceleration',0,1e9,false],
 ['stop_points','Net stop reference (points)',.000001,1e9,false],['max_hold_ms','Maximum sampled hold (ms)',1,600000,true],
 ['trail_activation_points','Trailing activation (points)',.000001,1e9,false],['trail_distance_points','Trailing distance (points)',.000001,1e9,false],
] as const;
type Reply={version:string;account_id:string;capture_id:string;contract:{provider:string;account:string;venue:string;underlying:string;expiry:string;symbol:string;side:'call'|'put';instrument_kind:string;lot_size:number};
 strike:number;observations:number;option_observations:number;status:'candidate'|'wait';reason:string|null;
 signal:null|{source_ms:number;callback_ms:number;spot:number;bid:number;ask:number;entry_cap:number;quantity:number};
 replay:null|{qualified:false;status:'completed'|'incomplete'|'missed_entry';reason:string;entry_ms:number|null;exit_ms:number|null;entry_debit:number|null;exit_credit:number|null;net_pnl:number|null;net_points:number|null};
 actual_net_pnl:null;qualified:false;live_entry_authorized:false;provider_entitlement_verified:false;exchange_sequence_verified:false;
 wire_arrival_verified:false;new_subscriptions:0;retention:'transient_memory_only';market_wide:false;performance_verified:false};
const finite=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x);
const positive=(x:unknown):x is number=>finite(x)&&x>0;
const stamp=(x:unknown):x is number=>positive(x)&&Number.isSafeInteger(x)&&x<=4102444800000;
export function validTransientScalp(x:Reply,scope:ReplayScope,expiry:string,symbol:string){
 try{
 const c=x.contract,s=x.signal,p=x.replay;
 if(x.version!=='pcr-transient-scalp-v1'||x.account_id!==scope.account||c.account!==scope.account||
 c.provider!=='kite'||c.venue!==scope.venue||c.venue!=='NFO'||c.underlying!==scope.underlying||c.expiry!==expiry||
 c.symbol!==symbol||c.instrument_kind!=='stock_option'||!['call','put'].includes(c.side)||!positive(x.strike)||
 !positive(c.lot_size)||!Number.isSafeInteger(c.lot_size)||!/^[a-f0-9]{32}$/.test(x.capture_id)||
 !Number.isSafeInteger(x.observations)||x.observations<0||x.observations>1024||
 !Number.isSafeInteger(x.option_observations)||x.option_observations<0||x.option_observations>x.observations||
 x.actual_net_pnl!==null||x.qualified!==false||x.live_entry_authorized!==false||
 x.provider_entitlement_verified!==false||x.exchange_sequence_verified!==false||x.wire_arrival_verified!==false||
 x.market_wide!==false||x.performance_verified!==false||x.new_subscriptions!==0||x.retention!=='transient_memory_only')return false;
 if(x.status==='wait')return s===null&&p===null&&typeof x.reason==='string';
 if(x.status!=='candidate'||x.option_observations<3||!s||!stamp(s.source_ms)||!stamp(s.callback_ms)||s.source_ms>s.callback_ms||
 ![s.spot,s.bid,s.ask,s.entry_cap,s.quantity].every(positive)||s.bid>s.ask||!Number.isSafeInteger(s.quantity)||s.quantity%c.lot_size!==0)return false;
 if(p===null)return typeof x.reason==='string';
 if(p.qualified!==false||!['completed','incomplete','missed_entry'].includes(p.status)||typeof p.reason!=='string'||
 (p.entry_ms===null)!==(p.entry_debit===null)||p.entry_ms!==null&&(!stamp(p.entry_ms)||p.entry_ms<=s.callback_ms||!positive(p.entry_debit)))return false;
 return p.status==='completed'?stamp(p.entry_ms)&&stamp(p.exit_ms)&&p.exit_ms>p.entry_ms&&positive(p.exit_credit)&&finite(p.net_pnl)&&finite(p.net_points):
 p.exit_ms===null&&p.exit_credit===null&&p.net_pnl===null&&p.net_points===null;
 }catch{return false;}
}
export function PcrTransientScalp({scope,expiry,symbols}:{scope:ReplayScope;expiry:string;symbols:string[]}){
 const [symbol,setSymbol]=useState(''),[values,setValues]=useState<Record<string,string>>({}),[mode,setMode]=useState<'fixed_target'|'trailing'>('fixed_target'),
 [structure,setStructure]=useState(true),[busy,setBusy]=useState(false),[reply,setReply]=useState<Reply|null>(null),[error,setError]=useState('');
 const lock=useRef(false);
 const params=Object.fromEntries(fields.map(([k,,min,max,integer])=>[k,explicitNumber(values[k]??'',min,max,integer)]));
 const valid=scope.venue==='NFO'&&symbols.includes(symbol)&&fields.every(([k])=>params[k]!==null)&&
 Number(params.min_entry_delay_ms)<=Number(params.max_entry_delay_ms)&&Number(params.trail_activation_points)>=Number(params.target_points);
 async function run(){
  if(!valid||lock.current)return;
  lock.current=true;setBusy(true);setError('');setReply(null);
  try{
   const x=await api.post<Reply>('/api/v1/kite/research-workspace/pcr/transient-scalp',
     {...params,account_id:scope.account,underlying:scope.underlying,exchange:scope.venue,expiry,symbol,exit_mode:mode,structure_exit:structure});
   if(!validTransientScalp(x,scope,expiry,symbol))throw new Error('Streaming research response could not be verified');
   setReply(x);
  }catch(e){setError(e instanceof Error?e.message:'Transient streaming research unavailable');}
  finally{lock.current=false;setBusy(false);}
 }
 const fmt=(v:number|null|undefined)=>v==null?'Unavailable':v.toLocaleString('en-IN',{maximumFractionDigits:2});
 return <section className="pcr-coverage" aria-label="Stock streaming scalp research">
 <h4>Stock streaming scalp</h4>
 <p>One explicit NFO stock-option contract. Existing full-mode stock and option subscriptions and a server-authorized Extended grant required. Bounded capture only; no subscriptions, saved quotes or orders. No automatic retry.</p>
 <details><summary>Scalp assumptions</summary><fieldset disabled={busy} className="pcr-replay-form">
 <label>Exact stock-option contract<select value={symbol} onChange={e=>{setSymbol(e.target.value);setReply(null);}}><option value="">Select contract</option>
 {symbols.map(s=><option key={s} value={s}>{s}</option>)}</select></label>
 {fields.map(([k,label,min,max,integer])=><label key={k}>{label}<input type="number" min={min} max={max} step={integer?'1':'any'}
 value={values[k]??''} onChange={e=>{setValues(v=>({...v,[k]:e.target.value}));setReply(null);}}/></label>)}
 <label>Exit mode<select value={mode} onChange={e=>{setMode(e.target.value==='trailing'?'trailing':'fixed_target');setReply(null);}}><option value="fixed_target">Fixed target</option><option value="trailing">Trailing</option></select></label>
 <label><input type="checkbox" checked={structure} onChange={e=>{setStructure(e.target.checked);setReply(null);}}/> Underlying structure exit</label>
 </fieldset></details>
 <button type="button" disabled={!valid||busy} onClick={()=>void run()}>{busy?'Collecting bounded stream…':'Evaluate existing stock stream'}</button>
 {error&&<p role="alert">{error}</p>}
 {reply&&<><p role="status">{reply.status==='wait'?'WAIT':'Unqualified sampled candidate'} · {reply.option_observations} option observations / {reply.observations} frames</p>
 <p>{reply.reason??reply.replay?.reason}</p>
 {reply.signal&&<details className="pcr-radar-card"><summary><div className="pcr-radar-top"><strong>{reply.contract.underlying} <small>{fmt(reply.signal.spot)}</small></strong><time>{new Date(reply.signal.source_ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})}</time></div>
 <div className="pcr-radar-main"><div><strong>{reply.strike} {reply.contract.side==='call'?'CE':'PE'}</strong><small>{reply.contract.expiry} · Scalp</small></div>
 <div><strong>{fmt(reply.signal.bid)}</strong><small>Observed decision bid</small></div></div>
 <small>Completed capture · {reply.replay?.status??'Incomplete'}</small></summary>
 <dl><div><dt>Decision bid / ask</dt><dd>{fmt(reply.signal.bid)} / {fmt(reply.signal.ask)}</dd></div>
 <div><dt>Frozen entry cap / quantity</dt><dd>{fmt(reply.signal.entry_cap)} / {reply.signal.quantity}</dd></div>
 <div><dt>Sampled net points / P&amp;L (₹)</dt><dd>{fmt(reply.replay?.net_points)} / {fmt(reply.replay?.net_pnl)}</dd></div>
 <div><dt>Actual P&amp;L</dt><dd>Unavailable</dd></div></dl><p>Not current prices or actual fills. PCR context and performance unverified.</p></details>}
 </>}
 </section>;
}
