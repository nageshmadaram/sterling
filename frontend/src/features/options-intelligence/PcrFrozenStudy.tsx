import {useRef,useState} from 'react';
import {api} from '../../utils/api';
import {batchFields,dateMs,validBatchReply,type BatchReply,type BatchRequest} from './PcrBatch';
import {explicitNumber} from './pcrReplaySelection';
import type {ReplayScope} from './PcrReplay';

const base='/api/v1/kite/research-workspace/pcr/studies';
const folds=['train','validation','test'] as const;
const dateFields=folds.flatMap(f=>[f+'_from',f+'_to']);
const id=(s:unknown):s is string=>typeof s==='string'&&/^[a-f0-9]{64}$/.test(s);
type Plan=Omit<BatchRequest,'account_id'|'from_date'|'to_date'>&Record<string,string|number>;
type Study={id:string;account_id:string;qualified:false;state:'registered'|'completed';created_ms:number;completed_ms:number|null;
 manifest:{qualified:false;plan:Plan;implementation:{version:string;calendar_policy:string;module_sha256:Record<string,string>}};
 result:null|{version:string;qualified:false;folds:Record<typeof folds[number],{from_date:string;to_date:string;snapshot_ids:string[];result:BatchReply['result']}>;
 capture_count:number;embargo_snapshot_ids:string[];observations:{id:string;source_ms:number;receipt:unknown}[];
 limitations:string[];receipt_causality_verified:false;walk_forward_verified:false;unseen_test_verified:false;performance_verified:false}};
const money=(v:number|null)=>v===null?'Unavailable':v.toLocaleString('en-IN',{style:'currency',currency:'INR'});
function validPlan(p:Plan){
  const dates=dateFields.map(k=>dateMs(String(p[k]??''))),expiry=dateMs(p.expiry);
  if(dates.some(d=>d===null)||expiry===null)return false;
  const [a,b,c,d,e,f]=dates as number[];
  const embargo=p.embargo_days;
  return typeof embargo==='number'&&Number.isInteger(embargo)&&embargo>=1&&embargo<=7&&
    a<=b&&c<=d&&e<=f&&c-b>embargo*86400000&&e-d>embargo*86400000&&f-a<=30*86400000&&f<=expiry&&
    batchFields.every(x=>typeof p[x.key]==='number'&&explicitNumber(String(p[x.key]),x.min,x.max,'integer' in x&&x.integer)!==null)&&
    p.min_delay_ms<=p.max_entry_delay_ms&&p.max_entry_delay_ms<=p.max_gap_ms;
}
export function validStudy(s:Study,scope:ReplayScope,expectedId?:string,expectedPlan?:Plan){
  try{
    const p=s.manifest.plan,m=s.manifest.implementation;
    if(!id(s.id)||(expectedId&&s.id!==expectedId)||s.account_id!==scope.account||s.qualified!==false||s.manifest.qualified!==false||
      p.underlying!==scope.underlying||p.exchange!==scope.venue||!validPlan(p)||
      (expectedPlan&&Object.keys(expectedPlan).some(k=>p[k]!==expectedPlan[k]))||
      m.version!=='pcr-frozen-continuation-study-v1'||typeof m.calendar_policy!=='string'||
      !m.module_sha256||Object.keys(m.module_sha256).length<1||!Object.values(m.module_sha256).every(id)||
      !Number.isSafeInteger(s.created_ms)||s.created_ms<=0)return false;
    if(s.state==='registered')return s.result===null&&s.completed_ms===null;
    const r=s.result;
    if(s.state!=='completed'||typeof s.completed_ms!=='number'||s.completed_ms<s.created_ms||!r||
      r.version!==m.version||r.qualified!==false||r.receipt_causality_verified!==false||r.walk_forward_verified!==false||
      r.unseen_test_verified!==false||r.performance_verified!==false||
      !Array.isArray(r.limitations)||!r.limitations.every(x=>typeof x==='string')||
      !Array.isArray(r.observations)||r.observations.length!==r.capture_count||r.capture_count>120||
      !r.observations.every(o=>id(o.id)&&Number.isSafeInteger(o.source_ms)&&o.source_ms>0)||
      !Array.isArray(r.embargo_snapshot_ids)||!r.embargo_snapshot_ids.every(id))return false;
    const assigned=[...r.embargo_snapshot_ids];
    for(const name of folds){
      const fold=r.folds[name],req={...p,account_id:scope.account,from_date:String(p[name+'_from']),to_date:String(p[name+'_to'])} as BatchRequest;
      if(!validBatchReply({account_id:scope.account,underlying:scope.underlying,exchange:scope.venue,
        from_date:fold.from_date,to_date:fold.to_date,rules:req,snapshot_ids:fold.snapshot_ids,
        calendar_policy:m.calendar_policy,limitations:r.limitations,result:fold.result},req))return false;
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
      <label>Study expiry<input type="date" required value={values.expiry??''} onChange={e=>change('expiry',e.target.value)}/></label>
      <label>Embargo days<input type="number" required min="1" max="7" step="1" value={values.embargo_days??''} onChange={e=>change('embargo_days',e.target.value)}/></label>
      {batchFields.map(f=><label key={f.key}>{f.label}<input required type="number" min={f.min} max={f.max} step={'integer' in f?'1':'any'} value={values[f.key]??''} onChange={e=>change(f.key,e.target.value)}/></label>)}
      <button type="submit" disabled={plan===null||busy}>Register frozen study</button>
    </fieldset></form>
    <label>Saved study ID<input value={lookup} disabled={busy} onChange={e=>{setLookup(e.target.value);setStudy(null);setError('');}}/></label>
    <button type="button" disabled={busy||!id(lookup)} onClick={()=>void request('load')}>Load saved study</button>
    {error&&<p role="alert">{error}</p>}
    {study&&<div aria-live="polite"><h4>{study.state==='registered'?'Registered — not evaluated':'Completed — unqualified research'}</h4>
      <p>Study ID: {study.id}</p>
      {study.state==='registered'&&<button type="button" disabled={busy} onClick={()=>void request('run')}>Evaluate frozen study</button>}
      {study.result&&<><p>{study.result.capture_count} captures · {study.result.embargo_snapshot_ids.length} excluded by date gaps. Missing outcomes are not zero-filled.</p>
        <div className="pcr-coverage-scroll"><table><caption>Complete-case observed outcomes</caption><thead><tr><th>Fold</th><th>Captures</th><th>Baseline P&amp;L</th><th>PCR P&amp;L</th><th>Rejected</th><th>Censored (baseline / PCR)</th></tr></thead>
        <tbody>{folds.map(name=>{const r=study.result!.folds[name].result;return <tr key={name}><th scope="row">{name}</th><td>{r.captures}</td><td>{money(r.baseline.observed_net_pnl)}</td><td>{money(r.challenger.observed_net_pnl)}</td><td>{r.context_rejected}</td><td>{r.baseline.incomplete} / {r.challenger.incomplete}</td></tr>;})}</tbody></table></div>
        {study.result.limitations.map(s=><p key={s}>{s}</p>)}
        <details><summary>Full saved result and observation provenance</summary><pre>{JSON.stringify(study.result,null,2)}</pre></details></>}
      <details><summary>Frozen assumptions and implementation hashes</summary><pre>{JSON.stringify(study.manifest,null,2)}</pre></details>
    </div>}
  </section>;
}
