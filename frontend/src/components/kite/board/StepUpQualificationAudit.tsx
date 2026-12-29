import React, {useState} from 'react';
import './StepUpQualifiedPane.css';
import {useEditionStore} from '../../../studio/editionStore';

export type AuditDecision={stage:number|null;state:'WAIT'|'NOT_QUALIFIED'|'UNAVAILABLE'|'QUALIFIED';reason:string;observed_at?:string;rank?:number|null;provisional_rank?:number|null;direction?:string|null;reward_risk?:number|null;market_state?:string;sector_state?:string};
export type AuditRow={key:string;symbol:string;sector:string|null;direction?:string|null;reward_risk?:number|null;provisional_rank?:number|null;unified_rank?:number|null;sectoral_rank?:number|null;market_state?:string;sector_state?:string;unified:AuditDecision;sectoral:AuditDecision};
const stages=['Core ladder','5-second confirmation','30-second momentum','Reward / risk','Stock trend','Market / sector','Relative strength / acceleration'];
const number=(x:number|null|undefined)=>typeof x==='number'&&Number.isFinite(x)?x.toFixed(2):'—';
export function StepUpQualificationAudit({rows,mode,historical=false,capacity=false}:{rows?:AuditRow[];mode:'unified'|'sectoral';historical?:boolean;capacity?:boolean}){
  const studio=useEditionStore(state=>state.pref.edition==='studio');
  const [include,setInclude]=useState(false);
  const [search,setSearch]=useState('');
  const [stage,setStage]=useState('all');
  const entries=(rows??[]).map(r=>({r,d:r[mode],rank:historical?r[mode].rank:r[mode==='unified'?'unified_rank':'sectoral_rank'],provisional:historical?r[mode].provisional_rank:r.provisional_rank}));
  const rejected=entries.filter(x=>x.d.state!=='QUALIFIED');
  const unavailable=entries.filter(x=>x.d.state==='UNAVAILABLE').length;
  const visible=(include?entries:rejected).filter(({r,d})=>
    (r.symbol+' '+r.key).toUpperCase().includes(search.trim().toUpperCase())&&
    (stage==='all'||(stage==='unknown'?d.stage===null:String(d.stage)===stage)))
    .sort((a,b)=>(a.provisional??Infinity)-(b.provisional??Infinity)||a.r.key.localeCompare(b.r.key));
  return <details className="stepup-audit">
    <summary><strong>Qualification audit</strong><span className="stepup-sub">{rows?rejected.length+' not qualified / pending · '+unavailable+' unavailable · '+entries.length+' tracked':'Evidence unavailable'}</span></summary>
    <div className="stepup-audit-content">
      <p className="stepup-sub">{historical?'Best recorded progress per stock and mode; ranks belong to the original observation, not a session-wide ranking.':'Current gate observations. A provisional rank is not a qualified rank.'} Missing data is not a failed signal.</p>
      {capacity&&<p role="status">Recording limit reached; audit may be incomplete.</p>}
      <div className="stepup-controls">
        <label className="stepup-audit-toggle"><input type="checkbox" checked={include} onChange={e=>setInclude(e.target.checked)}/> Include qualified</label>
        <input type="search" className="stepup-input" aria-label="Search audited stocks" placeholder="Search stock" value={search} onChange={e=>setSearch(e.target.value)}/>
        <select className="stepup-input" aria-label="Filter qualification stage" value={stage} onChange={e=>setStage(e.target.value)}><option value="all">All stages</option>{stages.map((s,i)=><option key={i} value={i}>{i===0?'Core':i+' · '+s}</option>)}<option value="unknown">Unavailable</option></select>
      </div>
      <div className="stepup-table-wrap" tabIndex={studio?0:undefined} role={studio?'region':undefined} aria-label={studio?'Qualification records':undefined}><table role="table" className="stepup-table stepup-audit-table" aria-label="Qualification audit"><thead role="rowgroup"><tr role="row">{['Stock','Side','Provisional rank','Qualified rank','R/R','Last passed','Stage / gate','Status / reason'].map(label=><th role="columnheader" scope="col" key={label}>{label}</th>)}</tr></thead><tbody role="rowgroup">
        {visible.map(({r,d,rank,provisional})=>{const direction=historical?d.direction:r.direction;return <tr role="row" key={r.key}><td role="cell" data-label="Stock" data-field="stock"><strong>{r.symbol}</strong><span className="stepup-sub">{r.sector??'Unclassified'}</span></td><td role="cell" data-label="Side" className="stepup-watch-side" data-side={direction==='BUY'?'CE':direction==='SELL'?'PE':undefined}>{direction==='BUY'?'CE':direction==='SELL'?'PE':'—'}</td><td role="cell" data-label="Provisional rank">{provisional??'—'}</td><td role="cell" data-label="Qualified rank">{rank??'—'}</td><td role="cell" data-label="Reward / risk">{number(historical?d.reward_risk:r.reward_risk)}</td><td role="cell" data-label="Last passed">{d.stage===null?'—':d.state==='QUALIFIED'?d.stage:d.stage===0?'—':d.stage===1?'Core':d.stage-1}</td><td role="cell" data-label="Stage / gate">{d.stage===null?'—':d.stage===0?'Core':d.stage+' · '+stages[d.stage]}{d.state==='QUALIFIED'&&d.stage===5&&mode==='unified'&&<span className="stepup-sub">Stage 6 not required</span>}</td><td role="cell" data-label="Status / reason" data-field="status"><strong className="stepup-audit-state" data-state={d.state}>{studio?(({WAIT:'Waiting',NOT_QUALIFIED:'Not qualified',UNAVAILABLE:'Unavailable',QUALIFIED:'Qualified'})[d.state]||d.state.replaceAll('_',' ')):d.state.replaceAll('_',' ')}</strong><span className="stepup-sub">{d.reason.replaceAll('_',' ')}</span>{d.observed_at&&<span className="stepup-sub">{d.observed_at.slice(11,19)} IST</span>}</td></tr>})}
        {!visible.length&&<tr><td colSpan={8}>{rows?'No matching recorded observations.':'No stage evidence recorded for this session.'}</td></tr>}
      </tbody></table></div>
    </div>
  </details>;
}
