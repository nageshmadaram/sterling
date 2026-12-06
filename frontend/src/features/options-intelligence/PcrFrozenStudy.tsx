import {useRef,useState} from 'react';
import {b0Fields,b0Features,parseB0Policy,validB0Policy,type B0Policy} from './pcrB0Policy';
import {api} from '../../utils/api';
import {batchFields,dateMs,validBatchReply,type BatchReply,type BatchRequest} from './PcrBatch';
import {explicitNumber} from './pcrReplaySelection';
import type {ReplayScope} from './PcrReplay';

const base='/api/v1/kite/research-workspace/pcr/studies';
const folds=['train','validation','test'] as const;
const dateFields=folds.flatMap(f=>[f+'_from',f+'_to']);
const id=(s:unknown):s is string=>typeof s==='string'&&/^[a-f0-9]{64}$/.test(s);
type B0Comparisons={alternative_strike:'one_step_itm';activation_rupees:number;giveback_rupees:number};
type Plan=Omit<BatchRequest,'account_id'|'from_date'|'to_date'>&{b0_policy?:B0Policy;b0_comparisons?:B0Comparisons;require_prospective_test?:boolean}&Record<string,string|number|boolean|B0Policy|B0Comparisons|undefined>;
const ablationArms=['price_only','fresh_additions','fresh_reductions','pcr_change','premium_confirmation','combined_continuation'] as const;
const removedFeatures=['net_additions','net_reductions','pcr_change','premium_confirmation'] as const;
const omittedArms=['without_net_additions','without_net_reductions','without_pcr_change','without_premium_confirmation'] as const;
type Arm=typeof ablationArms[number]|typeof omittedArms[number];
type MatchedRetention={full_candidates:number;omitted_candidates:number;additional_candidates:number;candidate_retention:number|null;
 additional_completed:number;additional_missed:number;additional_censored:number;additional_completed_net:number|null};
const costNames=['low','base','high'] as const;
type AblationSummary={eligible_windows:number;candidates:number;completed:number;missed:number;censored:number;rejected:number;
 observed_net_pnl:number|null;mean_completed_pnl:number|null;win_rate:number|null;profit_factor:number|null;
 completed_trade_drawdown:number|null;target_achieved_rate:number|null;mean_mfe:number|null;mean_mae:number|null;
 all_candidate_net_pnl:number|null;confidence_interval:null};
type Ablation={selection_exit_summary?:Record<string,Record<string,AblationSummary>>;version:string;qualified:false;actual_net_pnl:null;performance_verified:false;
 receipt_order_required:true;execution_causality_verified:false;costs:Record<typeof costNames[number],number>;
 captures:number;unused_tail_captures:number;windows:{status:'eligible'|'rejected';snapshot_ids:string[]}[];
 summary:Record<typeof costNames[number],Record<Arm,AblationSummary>>;
 matched_retention?:Record<typeof costNames[number],Record<typeof removedFeatures[number],MatchedRetention>>;limitations:string[]};
const armsFor=(a:Ablation):readonly Arm[]=>a.version==='pcr-receipt-ordered-ablation-v2'?[...ablationArms,...omittedArms]:ablationArms;
type Prospective={version:string;required:boolean;registered_ms:number;test_start_ms:number;test_observations:number;receipt_checked_observations:number;status:string;independent_unseen_test_verified:false;performance_verified:false};
type Study={id:string;account_id:string;qualified:false;state:'registered'|'completed';created_ms:number;completed_ms:number|null;
 manifest:{qualified:false;plan:Plan;implementation:{version:string;calendar_policy:string;module_sha256:Record<string,string>}};
 result:null|{prospective_registration?:Prospective;version:string;qualified:false;folds:Record<typeof folds[number],{from_date:string;to_date:string;snapshot_ids:string[];result:BatchReply['result'];ablation?:Ablation;b0?:Ablation}>;
 capture_count:number;embargo_snapshot_ids:string[];observations:{id:string;source_ms:number;receipt:unknown}[];
 limitations:string[];receipt_causality_verified:false;walk_forward_verified:false;unseen_test_verified:false;performance_verified:false}};
const money=(v:number|null)=>v===null?'Unavailable':v.toLocaleString('en-IN',{style:'currency',currency:'INR'});
function validPlan(p:Plan){
  if(p.require_prospective_test!==undefined&&typeof p.require_prospective_test!=='boolean')return false;
  if(p.b0_policy!==undefined&&(!validB0Policy(p.b0_policy)||p.cost_low_rupees===undefined||p.cost_high_rupees===undefined))return false;
  const dates=dateFields.map(k=>dateMs(String(p[k]??''))),expiry=dateMs(p.expiry);
  if(dates.some(d=>d===null)||expiry===null)return false;
  const [a,b,c,d,e,f]=dates as number[];
  const embargo=p.embargo_days;
  const low=p.cost_low_rupees,high=p.cost_high_rupees;
  if((low!==undefined||high!==undefined)&&!(typeof low==='number'&&typeof high==='number'&&Number.isFinite(low)&&Number.isFinite(high)&&0<=low&&low<p.cost_rupees&&p.cost_rupees<high&&high<=1e12))return false;
  return typeof embargo==='number'&&Number.isInteger(embargo)&&embargo>=1&&embargo<=7&&
    a<=b&&c<=d&&e<=f&&c-b>embargo*86400000&&e-d>embargo*86400000&&f-a<=30*86400000&&f<=expiry&&
    batchFields.every(x=>typeof p[x.key]==='number'&&explicitNumber(String(p[x.key]),x.min,x.max,'integer' in x&&x.integer)!==null)&&
    p.min_delay_ms<=p.max_entry_delay_ms&&p.max_entry_delay_ms<=p.max_gap_ms;
}
function validAblation(a:Ablation|undefined,p:Plan,ids:string[]){
 if(p.cost_low_rupees===undefined)return a===undefined;
 if(!a||!['pcr-receipt-ordered-ablation-v1','pcr-receipt-ordered-ablation-v2'].includes(a.version)||a.qualified!==false||a.actual_net_pnl!==null||
  a.performance_verified!==false||a.receipt_order_required!==true||a.execution_causality_verified!==false||
  a.costs.low!==p.cost_low_rupees||a.costs.base!==p.cost_rupees||a.costs.high!==p.cost_high_rupees||
  a.captures!==ids.length||!Number.isSafeInteger(a.unused_tail_captures)||a.unused_tail_captures<0||
  !Array.isArray(a.windows)||a.windows.length*p.window_size+a.unused_tail_captures!==ids.length||
  !a.windows.every(w=>['eligible','rejected'].includes(w.status)&&Array.isArray(w.snapshot_ids)&&w.snapshot_ids.length===p.window_size&&w.snapshot_ids.every(x=>id(x)&&ids.includes(x)))||
  !Array.isArray(a.limitations)||!a.limitations.every(x=>typeof x==='string'))return false;
 const seen=a.windows.flatMap(w=>w.snapshot_ids);
 if(new Set(seen).size!==seen.length)return false;
 const eligible=a.windows.filter(w=>w.status==='eligible').length;
 const validSummaries=costNames.every(c=>armsFor(a).every(arm=>{
  const x=a.summary[c][arm];
  const count=(n:unknown)=>typeof n==='number'&&Number.isSafeInteger(n)&&n>=0;
  const num=(n:unknown)=>n===null||typeof n==='number'&&Number.isFinite(n);
  return [x.eligible_windows,x.candidates,x.completed,x.missed,x.censored,x.rejected].every(count)&&
   x.eligible_windows===eligible&&x.rejected===a.windows.length-eligible&&x.candidates<=eligible&&
   x.completed+x.missed+x.censored===x.candidates&&x.confidence_interval===null&&
   [x.observed_net_pnl,x.mean_completed_pnl,x.win_rate,x.profit_factor,x.completed_trade_drawdown,x.target_achieved_rate,x.mean_mfe,x.mean_mae,x.all_candidate_net_pnl].every(num)&&
   (x.completed===0?x.observed_net_pnl===null:x.observed_net_pnl!==null);
 }));
 if(!validSummaries)return false;
 if(a.version==='pcr-receipt-ordered-ablation-v1')return a.matched_retention===undefined;
 return costNames.every(c=>removedFeatures.every((feature,i)=>{
  const r=a.matched_retention?.[c]?.[feature],full=a.summary[c].combined_continuation,omitted=a.summary[c][omittedArms[i]];
  if(!r||![r.full_candidates,r.omitted_candidates,r.additional_candidates,r.additional_completed,r.additional_missed,r.additional_censored].every(n=>Number.isSafeInteger(n)&&n>=0))return false;
  return r.full_candidates===full.candidates&&r.omitted_candidates===omitted.candidates&&
   r.additional_candidates===r.omitted_candidates-r.full_candidates&&
   r.additional_completed===omitted.completed-full.completed&&r.additional_missed===omitted.missed-full.missed&&r.additional_censored===omitted.censored-full.censored&&
   r.additional_completed+r.additional_missed+r.additional_censored===r.additional_candidates&&
   r.candidate_retention===(r.omitted_candidates?r.full_candidates/r.omitted_candidates:null)&&
   (r.additional_completed===0?r.additional_completed_net===null:typeof r.additional_completed_net==='number'&&Number.isFinite(r.additional_completed_net));
 }));
}
function validB0(a:Ablation|undefined,p:Plan,ids:string[]){
 if(!p.b0_policy)return a===undefined;
 if(!a||a.version!=='pcr-six-principle-b0-v1'||a.qualified!==false||a.actual_net_pnl!==null||
   a.performance_verified!==false||a.receipt_order_required!==true||a.execution_causality_verified!==false||
   a.costs.low!==p.cost_low_rupees||a.costs.base!==p.cost_rupees||a.costs.high!==p.cost_high_rupees||
   a.captures!==ids.length||!Number.isSafeInteger(a.unused_tail_captures)||a.unused_tail_captures<0||
   !Array.isArray(a.windows)||a.windows.length*p.window_size+a.unused_tail_captures!==ids.length||
   !a.windows.every(w=>['eligible','rejected'].includes(w.status)&&Array.isArray(w.snapshot_ids)&&w.snapshot_ids.length===p.window_size&&w.snapshot_ids.every(i=>ids.includes(i))))return false;
 const seen=a.windows.flatMap(w=>w.snapshot_ids);
 if(new Set(seen).size!==seen.length)return false;
 const names=['price_only','b0',...b0Features.map(f=>'plus_'+f),...b0Features.map(f=>'without_'+f)];
 const eligible=a.windows.filter(w=>w.status==='eligible').length;
 const count=(n:unknown)=>typeof n==='number'&&Number.isSafeInteger(n)&&n>=0;
 const num=(n:unknown)=>n===null||typeof n==='number'&&Number.isFinite(n);
 return costNames.every(c=>{
  const summary=a.summary[c] as Record<string,AblationSummary>;
  if(p.b0_comparisons&&(!a.selection_exit_summary?.[c]||!['atm_fixed','itm_fixed','atm_trailing','itm_trailing'].every(v=>{
    const r=a.selection_exit_summary?.[c]?.[v];return r&&[r.candidates,r.completed,r.missed,r.censored].every(count)&&r.completed+r.missed+r.censored===r.candidates&&num(r.observed_net_pnl);
  })))return false;
  if(Object.keys(summary).length!==names.length||!names.every(n=>{
   const r=summary[n];return r&&[r.candidates,r.completed,r.missed,r.censored,r.rejected,r.eligible_windows].every(count)&&
    r.eligible_windows===eligible&&r.rejected===a.windows.length-eligible&&r.candidates<=eligible&&r.completed+r.missed+r.censored===r.candidates&&
    [r.observed_net_pnl,r.mean_completed_pnl,r.win_rate,r.profit_factor,r.completed_trade_drawdown,r.target_achieved_rate,r.mean_mfe,r.mean_mae,r.all_candidate_net_pnl].every(num)&&r.confidence_interval===null;
  }))return false;
  const retention=a.matched_retention?.[c] as Record<string,MatchedRetention>|undefined;
  return retention&&b0Features.every(f=>{
   const r=retention[f],full=summary.b0.candidates,omitted=summary['without_'+f].candidates;
   return r&&[r.full_candidates,r.omitted_candidates,r.additional_candidates,r.additional_completed,r.additional_missed,r.additional_censored].every(count)&&
    r.full_candidates===full&&r.omitted_candidates===omitted&&r.additional_candidates===omitted-full&&
    r.additional_completed+r.additional_missed+r.additional_censored===r.additional_candidates&&
    r.candidate_retention===(omitted?full/omitted:null)&&num(r.additional_completed_net);
  });
 });
}
// Date-only form values use UTC for ordering; registration uses midnight IST.
const testStartIST=(value:string)=>{const day=dateMs(value);return day===null?null:day-19800000;};
function validProspective(x:Prospective,s:Study,p:Plan,count:number){
 const expected=testStartIST(String(p.test_from));
 return x.version==='pcr-prospective-registration-v1'&&x.required===(p.require_prospective_test??false)&&
  x.registered_ms===s.created_ms&&x.test_start_ms===expected&&x.test_observations===count&&
  Number.isSafeInteger(x.receipt_checked_observations)&&x.receipt_checked_observations>=0&&
  x.independent_unseen_test_verified===false&&x.performance_verified===false&&
  (x.required?x.receipt_checked_observations===count&&x.status===(count?'registration_and_receipts_checked':'no_test_observations'):
   x.receipt_checked_observations===0&&x.status==='not_required');
}
export function validStudy(s:Study,scope:ReplayScope,expectedId?:string,expectedPlan?:Plan){
  try{
    const p=s.manifest.plan,m=s.manifest.implementation;
    if(!id(s.id)||(expectedId&&s.id!==expectedId)||s.account_id!==scope.account||s.qualified!==false||s.manifest.qualified!==false||
      p.underlying!==scope.underlying||p.exchange!==scope.venue||!validPlan(p)||
      (expectedPlan&&Object.keys(expectedPlan).some(k=>JSON.stringify(p[k])!==JSON.stringify(expectedPlan[k])))||
      m.version!=='pcr-frozen-continuation-study-v1'||typeof m.calendar_policy!=='string'||
      !m.module_sha256||Object.keys(m.module_sha256).length<1||!Object.values(m.module_sha256).every(id)||
      !Number.isSafeInteger(s.created_ms)||s.created_ms<=0)return false;
    const testStart=testStartIST(String(p.test_from));
    if(p.require_prospective_test&&testStart!==null&&s.created_ms>=testStart)return false;
    if(s.state==='registered')return s.result===null&&s.completed_ms===null;
    const r=s.result;
    if(s.state!=='completed'||typeof s.completed_ms!=='number'||s.completed_ms<s.created_ms||!r||
      r.version!==m.version||r.qualified!==false||r.receipt_causality_verified!==false||r.walk_forward_verified!==false||
      r.unseen_test_verified!==false||r.performance_verified!==false||
      !Array.isArray(r.limitations)||!r.limitations.every(x=>typeof x==='string')||
      !Array.isArray(r.observations)||r.observations.length!==r.capture_count||r.capture_count>120||
      !r.observations.every(o=>id(o.id)&&Number.isSafeInteger(o.source_ms)&&o.source_ms>0)||
      !Array.isArray(r.embargo_snapshot_ids)||!r.embargo_snapshot_ids.every(id))return false;
    const prospective=r.prospective_registration;
    if(p.require_prospective_test&&!prospective)return false;
    if(prospective&&(!validProspective(prospective,s,p,r.folds.test.snapshot_ids.length)))return false;
    const assigned=[...r.embargo_snapshot_ids];
    for(const name of folds){
      const fold=r.folds[name],req={...p,account_id:scope.account,from_date:String(p[name+'_from']),to_date:String(p[name+'_to'])} as BatchRequest;
      if(!validBatchReply({account_id:scope.account,underlying:scope.underlying,exchange:scope.venue,
        from_date:fold.from_date,to_date:fold.to_date,rules:req,snapshot_ids:fold.snapshot_ids,
        calendar_policy:m.calendar_policy,limitations:r.limitations,result:fold.result},req))return false;
      if(!validAblation(fold.ablation,p,fold.snapshot_ids))return false;
      if(!validB0(fold.b0,p,fold.snapshot_ids))return false;
      assigned.push(...fold.snapshot_ids);
    }
    return assigned.length===r.capture_count&&new Set(assigned).size===assigned.length&&r.observations.every(o=>assigned.includes(o.id))&&
      new Set(r.observations.map(o=>o.id)).size===r.capture_count;
  }catch{return false;}
}

// A form draft can contain missing or invalid values. Only construct a Plan
// after every required numeric field has passed its shared field validator.
export function parseStudyPlan(values:Record<string,string>,scope:ReplayScope):Plan|null{
  const number=(key:typeof batchFields[number]['key'])=>{
    const f=batchFields.find(field=>field.key===key);
    return f?explicitNumber(values[key]??'',f.min,f.max,'integer' in f&&f.integer):null;
  };
  const window_size=number('window_size'),min_spot_bps=number('min_spot_bps'),
    min_imbalance=number('min_imbalance'),lots=number('lots'),cost_rupees=number('cost_rupees'),
    target_rupees=number('target_rupees'),stop_rupees=number('stop_rupees'),
    max_gap_ms=number('max_gap_ms'),min_delay_ms=number('min_delay_ms'),
    max_entry_delay_ms=number('max_entry_delay_ms'),
    embargo_days=explicitNumber(values.embargo_days??'',1,7,true);
  if(window_size===null||min_spot_bps===null||min_imbalance===null||lots===null||
      cost_rupees===null||target_rupees===null||stop_rupees===null||max_gap_ms===null||
      min_delay_ms===null||max_entry_delay_ms===null||embargo_days===null)return null;
  const plan:Plan={underlying:scope.underlying,exchange:scope.venue,expiry:values.expiry??'',
    train_from:values.train_from??'',train_to:values.train_to??'',
    validation_from:values.validation_from??'',validation_to:values.validation_to??'',
    test_from:values.test_from??'',test_to:values.test_to??'',
    window_size,min_spot_bps,min_imbalance,lots,cost_rupees,target_rupees,stop_rupees,
    max_gap_ms,min_delay_ms,max_entry_delay_ms,embargo_days};
  if(values.cost_low_rupees||values.cost_high_rupees){
    const low=explicitNumber(values.cost_low_rupees??'',0,1e12,false),high=explicitNumber(values.cost_high_rupees??'',0,1e12,false);
    if(low===null||high===null)return null;
    plan.cost_low_rupees=low;plan.cost_high_rupees=high;
  }
  if(values.b0_enabled==='yes'){
    const policy=parseB0Policy(values);if(!policy)return null;plan.b0_policy=policy;
  }
  if(values.b0_compare==='yes'){
    const activation=explicitNumber(values.b0_activation??'',0.000001,1e12,false),giveback=explicitNumber(values.b0_giveback??'',0.000001,1e12,false);
    if(!plan.b0_policy||activation===null||giveback===null)return null;
    plan.b0_comparisons={alternative_strike:'one_step_itm',activation_rupees:activation,giveback_rupees:giveback};
  }
  if(values.require_prospective_test==='yes'){
    const start=testStartIST(plan.test_from as string);if(start===null||start<=Date.now())return null;
    plan.require_prospective_test=true;
  }
  return validPlan(plan)?plan:null;
}

export function PcrFrozenStudy({scope}:{scope:ReplayScope}){
  const [values,setValues]=useState<Record<string,string>>({}),[lookup,setLookup]=useState('');
  const [study,setStudy]=useState<Study|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const lock=useRef(false);
  const plan=parseStudyPlan(values,scope);
  function change(key:string,value:string){setValues(v=>({...v,[key]:value}));setStudy(null);setError('');}
  async function request(mode:'register'|'load'|'run'){
    if(lock.current||mode==='register'&&plan===null||mode==='load'&&!id(lookup)||mode==='run'&&study?.state!=='registered')return;
    const expected=mode==='load'?lookup:mode==='run'?study!.id:undefined;
    const expectedPlan=mode==='register'?plan??undefined:mode==='run'?study?.manifest.plan:undefined;
    lock.current=true;setBusy(true);setError('');setStudy(null);
    try{
      const x=mode==='register'?await api.post<Study>(base,{account_id:scope.account,...plan}):
        mode==='load'?await api.get<Study>(base+'/'+lookup+'?'+new URLSearchParams({account_id:scope.account})):
        await api.post<Study>(base+'/run',{account_id:scope.account,study_id:expected});
      if(!validStudy(x,scope,expected,expectedPlan)||
          mode==='run'&&x.state!=='completed')throw new Error('Study identity, scope or result coverage could not be verified');
      setStudy(x);setLookup(x.id);
    }catch(e){setError(e instanceof Error?e.message:'Study unavailable');}
    finally{lock.current=false;setBusy(false);}
  }
  return <section className="pcr-coverage" aria-label="PCR frozen studies">
    <h3>Frozen chronological study</h3>
    <p>Register fixed assumptions before evaluation. Three ordered date folds with calendar-day gaps; at most 120 saved captures across 31 days. No training, optimization or independently unseen test claim.</p>
    <form onSubmit={e=>{e.preventDefault();void request('register');}}><fieldset disabled={busy} className="pcr-replay-form">
      {dateFields.map(k=><label key={k}>{k.replace('_',' ')}<input type="date" required value={values[k]??''} onChange={e=>change(k,e.target.value)}/></label>)}
      <label><input type="checkbox" checked={values.require_prospective_test==='yes'} onChange={e=>change('require_prospective_test',e.target.checked?'yes':'')}/> Require registration before the test period</label>
      {values.require_prospective_test==='yes'&&<p>The test date must start in the future (IST). Test observations require original acquisition receipts after registration. This does not establish independently unseen data or sufficient evidence.</p>}
      <label>Study expiry<input type="date" required value={values.expiry??''} onChange={e=>change('expiry',e.target.value)}/></label>
      <label>Embargo days<input type="number" required min="1" max="7" step="1" value={values.embargo_days??''} onChange={e=>change('embargo_days',e.target.value)}/></label>
      {batchFields.map(f=><label key={f.key}>{f.label}<input required type="number" min={f.min} max={f.max} step={'integer' in f?'1':'any'} value={values[f.key]??''} onChange={e=>change(f.key,e.target.value)}/></label>)}
      <label>Low round-trip cost sensitivity (optional, ₹)<input type="number" min="0" step="any" value={values.cost_low_rupees??''} onChange={e=>change('cost_low_rupees',e.target.value)}/></label>
      <label>High round-trip cost sensitivity (optional, ₹)<input type="number" min="0" step="any" value={values.cost_high_rupees??''} onChange={e=>change('cost_high_rupees',e.target.value)}/></label>
      <p>Provide both low and high costs around the base cost to freeze the receipt-ordered filter and leave-one-out comparison.</p>
      <label><input type="checkbox" checked={values.b0_enabled==='yes'} onChange={e=>change('b0_enabled',e.target.checked?'yes':'')}/> Include six-principle B0 experiment</label>
      {values.b0_enabled==='yes'&&<><p>Define each principle for CE and PE independently. No calibrated defaults. Missing selected evidence rejects the shared comparison window. Both cost sensitivities are required.</p>
      {(['call','put'] as const).map(side=><details key={side}><summary>{side==='call'?'CE':'PE'} principle definitions</summary>{b0Features.map(g=>{const key=side+'_'+g;return <fieldset key={g}><legend>{g.replaceAll('_',' ')}</legend>
       <label>Evidence measure<select value={values[key+'_field']??''} onChange={e=>change(key+'_field',e.target.value)}><option value="">Choose a measure</option>{b0Fields[g].map(f=><option key={f} value={f}>{f.replaceAll('_',' ')}</option>)}</select></label>
       <label>Comparison<select value={values[key+'_op']??''} onChange={e=>change(key+'_op',e.target.value)}><option value="">Choose comparison</option><option value="gte">At least</option><option value="lte">At most</option></select></label>
       <label>Explicit threshold<input type="number" step="any" value={values[key+'_value']??''} onChange={e=>change(key+'_value',e.target.value)}/></label>
      </fieldset>;})}</details>)}</>}
      {values.b0_enabled==='yes'&&<><label><input type="checkbox" checked={values.b0_compare==='yes'} onChange={e=>change('b0_compare',e.target.checked?'yes':'')}/> Compare ATM versus one-step ITM and fixed versus trailing exit</label>
      {values.b0_compare==='yes'&&<><p>The alternative strike is chosen at decision time. Missing later depth censors the result. Trailing triggers liquidate only at a later observed book.</p>
      <label>Trailing activation net profit (₹)<input type="number" step="any" min="0.000001" value={values.b0_activation??''} onChange={e=>change('b0_activation',e.target.value)}/></label>
      <label>Trailing giveback (₹)<input type="number" step="any" min="0.000001" value={values.b0_giveback??''} onChange={e=>change('b0_giveback',e.target.value)}/></label></>}</>}
      <button type="submit" disabled={plan===null||busy}>Register frozen study</button>
    </fieldset></form>
    <label>Saved study ID<input value={lookup} disabled={busy} onChange={e=>{setLookup(e.target.value);setStudy(null);setError('');}}/></label>
    <button type="button" disabled={busy||!id(lookup)} onClick={()=>void request('load')}>Load saved study</button>
    {error&&<p role="alert">{error}</p>}
    {study&&<div aria-live="polite"><h4>{study.state==='registered'?'Registered — not evaluated':'Completed — unqualified research'}</h4>
      <p>Study ID: {study.id}</p>
      {study.state==='registered'&&<button type="button" disabled={busy} onClick={()=>void request('run')}>Evaluate frozen study</button>}
      {study.result?.prospective_registration&&<p>Prospective registration: {study.result.prospective_registration.status==='no_test_observations'?'No test observations recorded':study.result.prospective_registration.status==='registration_and_receipts_checked'?'Registration and receipt chronology checked':'Not required for this study'}. {study.result.prospective_registration.receipt_checked_observations} of {study.result.prospective_registration.test_observations} test receipts checked. Independent unseen-test access and performance remain unverified.</p>}
      {study.result&&<><p>{study.result.capture_count} captures · {study.result.embargo_snapshot_ids.length} excluded by date gaps. Missing outcomes are not zero-filled.</p>
        <div className="pcr-coverage-scroll"><table><caption>Complete-case observed outcomes</caption><thead><tr><th>Fold</th><th>Captures</th><th>Baseline P&amp;L</th><th>PCR P&amp;L</th><th>Rejected</th><th>Censored (baseline / PCR)</th></tr></thead>
        <tbody>{folds.map(name=>{const r=study.result!.folds[name].result;return <tr key={name}><th scope="row">{name}</th><td>{r.captures}</td><td>{money(r.baseline.observed_net_pnl)}</td><td>{money(r.challenger.observed_net_pnl)}</td><td>{r.context_rejected}</td><td>{r.baseline.incomplete} / {r.challenger.incomplete}</td></tr>;})}</tbody></table></div>
        {folds.map(name=>{const a=study.result!.folds[name].ablation;return a&&<details key={name}><summary>{name}: receipt-ordered filter ablation and cost sensitivity</summary>
          <div className="pcr-coverage-scroll"><table><thead><tr><th>Arm</th><th>Cost (₹)</th><th>Complete / candidates</th><th>Net P&amp;L</th><th>Missed / censored</th><th>Drawdown</th><th>Profit factor</th></tr></thead>
          <tbody>{costNames.flatMap(c=>armsFor(a).map(arm=>{const r=a.summary[c][arm];return <tr key={c+arm}><th>{arm.replaceAll('_',' ')}</th><td>{money(a.costs[c])}</td><td>{r.completed}/{r.candidates}</td><td>{money(r.observed_net_pnl)}</td><td>{r.missed}/{r.censored}</td><td>{money(r.completed_trade_drawdown)}</td><td>{r.profit_factor?.toFixed(2)??'Unavailable'}</td></tr>;}))}</tbody></table></div>
          {a.matched_retention&&<div className="pcr-coverage-scroll"><table><caption>Matched feature-removal coverage (base costs)</caption>
          <thead><tr><th>Omitted feature</th><th>Combined / omitted candidates</th><th>Candidate retention</th><th>Additional completed / missed / censored</th><th>Additional completed sampled net</th></tr></thead>
          <tbody>{removedFeatures.map(feature=>{const r=a.matched_retention!.base[feature];return <tr key={feature}><th scope="row">{feature.replaceAll('_',' ')}</th><td>{r.full_candidates}/{r.omitted_candidates}</td><td>{r.candidate_retention===null?'Unavailable':(r.candidate_retention*100).toFixed(2)+'%'}</td><td>{r.additional_completed}/{r.additional_missed}/{r.additional_censored}</td><td>{money(r.additional_completed_net)}</td></tr>;})}</tbody></table><p>Eligibility retention only. No profitability, statistical independence or full B0 qualification.</p></div>}
          <p>Rejected windows: {a.windows.filter(w=>w.status==='rejected').length} · unused captures: {a.unused_tail_captures}</p>{a.limitations.map(l=><p key={l}>{l}</p>)}</details>;})}
        {study.result.limitations.map(s=><p key={s}>{s}</p>)}
        {folds.map(f=>{const b=study.result?.folds[f].b0;return b&&<div key={f}><h4>{f} six-principle B0</h4><p>Matched fixed ATM and later-book exits. Hypothetical outcomes; no qualification or demonstrated retention target.</p>{costNames.map(c=><div key={c}><h5>{c} cost</h5><table><thead><tr><th>Arm</th><th>Candidates</th><th>Completed</th><th>Missed / censored</th><th>Observed net</th></tr></thead><tbody>{Object.entries({...b.summary[c],...b.selection_exit_summary?.[c]}).map(([arm,r])=><tr key={arm}><th>{arm.replaceAll('_',' ')}</th><td>{r.candidates}</td><td>{r.completed}</td><td>{r.missed} / {r.censored}</td><td>{money(r.observed_net_pnl)}</td></tr>)}</tbody></table></div>)}</div>;})}
        <details><summary>Full saved result and observation provenance</summary><pre>{JSON.stringify(study.result,null,2)}</pre></details></>}
      <details><summary>Frozen assumptions and implementation hashes</summary><pre>{JSON.stringify(study.manifest,null,2)}</pre></details>
    </div>}
  </section>;
}
