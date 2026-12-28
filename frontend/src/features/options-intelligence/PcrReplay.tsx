import {useRef,useState} from 'react';
import {useArcPageTitle} from '../../studio/arc/pageTitles';
import {api} from '../../utils/api';
import {PcrBatch} from './PcrBatch';
import {PcrFrozenStudy} from './PcrFrozenStudy';
import {PcrStrikeComparison} from './PcrStrikeComparison';
import {PcrSixPrinciples,validEvidence,type EvidenceReply} from './PcrSixPrinciples';
import {explicitNumber,replaySequence,type ReplayIndexRow} from './pcrReplaySelection';

export type ReplayScope={account:string;underlying:string;venue:'NFO'|'BFO'};
type Index={account_id:string;underlying:string;exchange:string;rows:ReplayIndexRow[];truncated:boolean};
type Result={status:'completed'|'incomplete';reason:string;entry_debit:number|null;exit_credit:number|null;
  net_pnl:number|null;sampled_mfe:number|null;sampled_mae:number|null;observations:number;entry_ms:number|null;exit_ms:number|null};
type Reply={account_id:string;snapshot_ids:string[];underlying:string;exchange:string;expiry:string;strike:number;result:Result;limitations:string[];calendar_policy:string};
type TrialDecision={version:string;decision_evidence_ms:number;strike:number;side:'call'|'put'|null;
  baseline_candidate:boolean;challenger_candidate:boolean;qualified:false;checks:Record<string,boolean>;
  spot_returns_bps:number[];addition_imbalance:number|null;reduction_imbalance:number|null;
  pcr_before:number|null;pcr_after:number|null;premium_change_pct:number|null};
type TrialReply=Omit<Reply,'strike'|'result'>&{result:{decision:TrialDecision;shared_outcome:Partial<Result>|null;
  baseline_status:string;challenger_status:string;interpretation:string}};
const base='/api/v1/kite/research-workspace/pcr';
const decimal=(n:number|null)=>typeof n==='number'&&Number.isFinite(n)?n.toFixed(3):'Unavailable';
const time=(x:number|null)=>x===null?'Unavailable':new Date(x).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'});
const money=(x:number|null)=>x===null||!Number.isFinite(x)?'Unavailable':x.toLocaleString('en-IN',{style:'currency',currency:'INR'});
const initial={expiry:'',strike:'',lots:'1',cost:'',target:'',stop:'',gap:'',delay:'',maxDelay:'',minSpot:'',minImbalance:''};
export function PcrReplay({scope}:{scope:ReplayScope}){
  const [batchMode,setBatchMode]=useState(false);
  const [studyMode,setStudyMode]=useState(false);
  const [comparisonMode,setComparisonMode]=useState(false);
  useArcPageTitle('pcr',studyMode?'Frozen PCR studies':comparisonMode?'Strike comparison':batchMode?'PCR batch comparison':'PCR replay');
  const [index,setIndex]=useState<Index|null>(null);
  const [start,setStart]=useState(''),[end,setEnd]=useState('');
  const [side,setSide]=useState<'call'|'put'|'dual'>('call');
  const [form,setForm]=useState(initial);
  const [result,setResult]=useState<Reply|null>(null);
  const [trial,setTrial]=useState<TrialReply|null>(null);
  const [evidence,setEvidence]=useState<EvidenceReply|null>(null);
  const [study,setStudy]=useState<'manual'|'continuation'|'evidence'>('manual');
  const [message,setMessage]=useState('');
  const [busy,setBusy]=useState(false);
  const lock=useRef(false);
  const selected=index?replaySequence(index.rows,start,end):null;
  const strike=explicitNumber(form.strike,.000001,1e12),lots=explicitNumber(form.lots,1,20,true);
  const cost=explicitNumber(form.cost,0,1e12),target=explicitNumber(form.target,.000001,1e12),stop=explicitNumber(form.stop,.000001,1e12);
  const gap=explicitNumber(form.gap,1,180000,true),delay=explicitNumber(form.delay,1,180000,true),maxDelay=explicitNumber(form.maxDelay,1,180000,true);
  const minSpot=explicitNumber(form.minSpot,.000001,1000),minImbalance=explicitNumber(form.minImbalance,0,1);
  const studyValid=study==='manual'?strike!==null:Boolean(selected&&selected.length>=5&&minSpot!==null&&minImbalance!==null);
  const expiryValid=/^\d{4}-\d{2}-\d{2}$/.test(form.expiry);
  const valid=study==='evidence'?Boolean(selected?.length===3&&expiryValid):Boolean(selected&&expiryValid&&studyValid&&lots!==null&&
    cost!==null&&target!==null&&stop!==null&&gap!==null&&delay!==null&&maxDelay!==null&&delay<=maxDelay&&maxDelay<=gap);
  function edit(key:keyof typeof initial,value:string){setForm(p=>({...p,[key]:value}));setResult(null);setTrial(null);setEvidence(null);}
  async function load(){
    if(lock.current)return;lock.current=true;setBusy(true);setResult(null);setTrial(null);setEvidence(null);setMessage('');setIndex(null);setStart('');setEnd('');
    try{
      const x=await api.get<Index>(base+'/replay-index?'+new URLSearchParams({account_id:scope.account,underlying:scope.underlying,exchange:scope.venue}));
      if(x.account_id!==scope.account||x.underlying!==scope.underlying||x.exchange!==scope.venue||!Array.isArray(x.rows)||
        x.rows.length>200||x.rows.some(r=>!r||! /^[a-f0-9]{64}$/.test(r.id)||!Number.isSafeInteger(r.asof_ms)||r.asof_ms<=0||r.asof_ms>4102444800000))
        throw new Error('Archive index scope or data not verified');
      setIndex(x);
    }catch(e){setMessage(e instanceof Error?e.message:'Archive index unavailable');}
    finally{lock.current=false;setBusy(false);}
  }
  async function run(){
    if(lock.current||!valid||!selected)return;
    lock.current=true;setBusy(true);setMessage('');setResult(null);setTrial(null);setEvidence(null);
    try{
      if(study==='evidence'){
        const x=await api.post<EvidenceReply>(base+'/six-principles',{account_id:scope.account,underlying:scope.underlying,exchange:scope.venue,snapshot_ids:selected,expiry:form.expiry});
        if(!validEvidence(x,scope,selected,form.expiry))throw new Error('PCR evidence response scope or data not verified');
        setEvidence(x);
        return;
      }
      if(study==='continuation'){
        const x=await api.post<TrialReply>(base+'/continuation-trial',{account_id:scope.account,snapshot_ids:selected,
          expiry:form.expiry,min_spot_bps:minSpot,min_imbalance:minImbalance,lots,cost_rupees:cost,
          target_rupees:target,stop_rupees:stop,max_gap_ms:gap,min_delay_ms:delay,max_entry_delay_ms:maxDelay});
        if(x.account_id!==scope.account||x.underlying!==scope.underlying||x.exchange!==scope.venue||
          x.expiry!==form.expiry||!Array.isArray(x.snapshot_ids)||x.snapshot_ids.length!==selected.length||
          x.snapshot_ids.some((id,i)=>id!==selected[i])||!x.result?.decision||x.result.decision.qualified!==false||
          x.result.decision.version!=='pcr-continuation-ablation-v1')
          throw new Error('Research trial response scope not verified');
        setTrial(x);
        return;
      }
      const x=await api.post<Reply>(base+'/sampled-replay',{account_id:scope.account,snapshot_ids:selected,expiry:form.expiry,
        strike,side,lots,cost_rupees:cost,target_rupees:target,stop_rupees:stop,max_gap_ms:gap,min_delay_ms:delay,max_entry_delay_ms:maxDelay});
      if(x.account_id!==scope.account||x.underlying!==scope.underlying||x.exchange!==scope.venue||
         x.expiry!==form.expiry||x.strike!==strike||!Array.isArray(x.snapshot_ids)||x.snapshot_ids.length!==selected.length||
         x.snapshot_ids.some((id,i)=>id!==selected[i])||!x.result||!['completed','incomplete'].includes(x.result.status))
         throw new Error('Replay response scope not verified');
      setResult(x);
    }catch(e){setMessage(e instanceof Error?e.message:'Replay unavailable');}
    finally{lock.current=false;setBusy(false);}
  }
  const fields: {key:keyof typeof initial;label:string;type:string;step?:string}[]=[
    {key:'expiry',label:'Exact expiry',type:'date'},{key:'strike',label:'Strike',type:'number',step:'any'},
    {key:'lots',label:'Lots per leg',type:'number',step:'1'},{key:'cost',label:'Additional round-trip cost (₹)',type:'number',step:'any'},
    {key:'target',label:'Net target (₹)',type:'number',step:'any'},{key:'stop',label:'Net stop loss (₹)',type:'number',step:'any'},
    {key:'gap',label:'Maximum observation gap (ms)',type:'number',step:'1'},
    {key:'minSpot',label:'Minimum spot move per interval (bps)',type:'number',step:'any'},
    {key:'minImbalance',label:'Minimum OI imbalance (0–1)',type:'number',step:'any'},
    {key:'delay',label:'Minimum entry delay (ms)',type:'number',step:'1'},
    {key:'maxDelay',label:'Maximum entry delay (ms)',type:'number',step:'1'}];
  if(studyMode)return <section className="pcr-coverage"><button type="button" onClick={()=>setStudyMode(false)}>Back to sampled replay</button><PcrFrozenStudy key={JSON.stringify(scope)} scope={scope}/></section>;
  if(comparisonMode)return <section className="pcr-coverage"><button type="button" onClick={()=>setComparisonMode(false)}>Back to sampled replay</button><PcrStrikeComparison key={JSON.stringify(scope)} scope={scope}/></section>;
  if(batchMode)return <section className="pcr-coverage"><button type="button" onClick={()=>setBatchMode(false)}>Back to sampled replay</button><PcrBatch scope={scope}/></section>;
  return <section className="pcr-coverage" aria-label="PCR sampled replay">
    <button type="button" disabled={busy} onClick={()=>setBatchMode(true)}>Chronological batch comparison</button>
    <button type="button" disabled={busy} onClick={()=>setStudyMode(true)}>Frozen research studies</button>
    <button type="button" disabled={busy} onClick={()=>setComparisonMode(true)}>Comparative strike research</button>
    <h3>Historical replay</h3><p>{scope.underlying} · {scope.venue} · Kite saved observations</p>
    <p>Manual sample evaluation, not an automated backtest. No live quote substitution or interpolation.</p>
    <button type="button" disabled={busy} onClick={()=>void load()}>Load saved observation index</button>
    {index&&<p>{index.rows.length} chain captures returned{index.truncated?' · latest 200 only':''}. Select a contiguous range of 3–120 distinct source times. Legacy records with missing quote evidence may be rejected.</p>}
    {index&&index.rows.length>=3&&<form onSubmit={e=>{e.preventDefault();void run();}}>
      <fieldset disabled={busy} className="pcr-replay-form">
        <label>First decision observation<select value={start} onChange={e=>{setStart(e.target.value);setResult(null);setTrial(null);setEvidence(null);}}><option value="">Select start</option>{index.rows.map(r=><option key={r.id} value={r.id}>{time(r.asof_ms)} · {r.id.slice(0,8)}</option>)}</select></label>
        <label>Last observation<select value={end} onChange={e=>{setEnd(e.target.value);setResult(null);setTrial(null);setEvidence(null);}}><option value="">Select end</option>{index.rows.map(r=><option key={r.id} value={r.id}>{time(r.asof_ms)} · {r.id.slice(0,8)}</option>)}</select></label>
        <label>Research method<select value={study} onChange={e=>{setStudy(e.target.value as typeof study);setResult(null);setTrial(null);setEvidence(null);}}><option value="manual">Manual contract replay</option><option value="continuation">Price-only vs PCR continuation</option><option value="evidence">Six-principle evidence</option></select></label>
        {study==='manual'&&<label>Position<select value={side} onChange={e=>{setSide(e.target.value as typeof side);setResult(null);setTrial(null);setEvidence(null);}}><option value="call">CE</option><option value="put">PE</option><option value="dual">CE + PE (expiry NIFTY/SENSEX)</option></select></label>}
        {fields.filter(f=>study==='evidence'?f.key==='expiry':study==='manual'?!['minSpot','minImbalance'].includes(f.key):f.key!=='strike').map(f=><label key={f.key}>{f.label}<input required type={f.type} step={f.step} value={form[f.key]} onChange={e=>edit(f.key,e.target.value)}/></label>)}
        <p>{selected?selected.length+' selected observations':'Select a valid ordered range.'} {study==='evidence'?'Exactly three ordered observations required. No hypothetical trade is evaluated.':'Spread is already modeled by depth; enter additional charges and slippage only. Zero is an explicit cost assumption, not verified zero fees.'}</p>
        {study==='continuation'&&<p>First three captures determine the hypothesis and ATM strike. At least two later observations evaluate the outcome. Explicit thresholds are uncalibrated; do not select samples using known future returns.</p>}
        <button type="submit" disabled={!valid||busy}>{study==='evidence'?'Evaluate six-principle evidence':study==='continuation'?'Compare research hypotheses':'Evaluate sampled outcome'}</button>
      </fieldset>
    </form>}
    {message&&<p role="alert">{message}</p>}
    {evidence&&<PcrSixPrinciples reply={evidence}/>}
    {trial&&<div className="pcr-radar-card" aria-live="polite">
      <h4>Matched continuation trial — unvalidated</h4>
      <p>{trial.result.decision.side?trial.result.decision.strike+' '+(trial.result.decision.side==='call'?'CE':'PE'):'No directional candidate'} · Decision evidence {time(trial.result.decision.decision_evidence_ms)} IST</p>
      <dl><div><dt>Price-only baseline</dt><dd>{trial.result.decision.baseline_candidate?'Candidate':'No candidate'}</dd></div>
        <div><dt>PCR challenger</dt><dd>{trial.result.decision.challenger_candidate?'Candidate':'No candidate'}</dd></div>
        <div><dt>OI addition imbalance</dt><dd>{decimal(trial.result.decision.addition_imbalance)}</dd></div>
        <div><dt>OI reduction imbalance</dt><dd>{decimal(trial.result.decision.reduction_imbalance)}</dd></div>
        <div><dt>Prior PCR / latest PCR</dt><dd>{decimal(trial.result.decision.pcr_before)} / {decimal(trial.result.decision.pcr_after)}</dd></div>
        <div><dt>Selected premium change (%)</dt><dd>{decimal(trial.result.decision.premium_change_pct)}</dd></div></dl>
      {Object.entries(trial.result.decision.checks).map(([name,passed])=><p key={name}>{name.replace(/_/g,' ')}: {passed?'Condition met':'Condition not met'}</p>)}
      <p>Shared hypothetical outcome: {trial.result.shared_outcome?.status==='completed'?money(trial.result.shared_outcome.net_pnl??null):'Unavailable / no completed outcome'}</p>
      {trial.result.shared_outcome&&<p>{trial.result.shared_outcome.reason}</p>}
      <p>{trial.result.interpretation}. A single result does not demonstrate incremental profitability.</p>
      {trial.limitations.map(s=><p key={s}>{s}</p>)}
    </div>}
    {result&&<div className="pcr-radar-card" aria-live="polite"><h4>{result.result.status==='completed'?'Sampled outcome':'Incomplete — no outcome assigned'}</h4><p>{result.result.reason}</p>
      <dl><div><dt>Entry debit</dt><dd>{money(result.result.entry_debit)}</dd></div><div><dt>Exit credit</dt><dd>{money(result.result.exit_credit)}</dd></div><div><dt>Net hypothetical P&amp;L</dt><dd>{money(result.result.net_pnl)}</dd></div><div><dt>Sampled MFE</dt><dd>{money(result.result.sampled_mfe)}</dd></div><div><dt>Sampled MAE</dt><dd>{money(result.result.sampled_mae)}</dd></div><div><dt>Observations evaluated</dt><dd>{result.result.observations}</dd></div><div><dt>Entry quote time IST</dt><dd>{time(result.result.entry_ms)}</dd></div><div><dt>Exit quote time IST</dt><dd>{time(result.result.exit_ms)}</dd></div></dl>
      <p>Calendar policy: {result.calendar_policy}</p>{result.limitations.map(s=><p key={s}>{s}</p>)}
    </div>}
  </section>;
}
