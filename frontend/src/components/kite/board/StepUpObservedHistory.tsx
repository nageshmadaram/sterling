import React from 'react';
import {useQuery} from '@tanstack/react-query';
import {useKiteStatus} from '../../../hooks/useKite';
import {useIsSimulation} from '../../../store/useViewStore';
import {api} from '../../../utils/api';
import './StepUpQualifiedPane.css';
import {StepUpQualificationAudit,type AuditRow} from './StepUpQualificationAudit';

type Row={rank?:number;sector_rank?:number;highlighted?:boolean;observation_id:string;mode:'unified'|'sectoral';key:string;symbol:string;sector:string|null;watch_side:'CE'|'PE';ltp:number;entry:number;stop:number;target:number;reward_risk:number;qualified_at:string;received_at:string;actionable:false;outcome:'NOT_TRACKED'};
type History={audit?:AuditRow[];audit_capacity_reached?:boolean;session_date:string;rows:Row[];reason:string|null;live_execution:false;research_only:true;active_state_restorable:false;capacity_reached:boolean};
const dateIst=(offset=0)=>new Date(Date.now()+330*60000+offset*86400000).toISOString().slice(0,10);
const px=(v:number)=>Number.isFinite(v)?v.toFixed(2):'—';
export function StepUpObservedHistory({day,mode}:{day:string;mode:'unified'|'sectoral'}){
  const broker=useKiteStatus();
  const sim=useIsSimulation();
  const account=(broker.data as {account_id?:string|null}|undefined)?.account_id??'';
  const enabled=!sim&&!!account&&day>=dateIst(-89)&&day<=dateIst();
  const q=useQuery<History>({queryKey:['stepup-observed-history',account,day],
    queryFn:({signal})=>api.get<History>('/api/v1/stepup/next-observed-history?'+new URLSearchParams({account_id:account,session_date:day}),{signal}),
    enabled,retry:false,refetchInterval:day===dateIst()?30000:false,gcTime:0});
  const result=enabled&&!q.isError&&q.data?.session_date===day&&q.data.research_only===true&&q.data.live_execution===false&&q.data.active_state_restorable===false?q.data:undefined;
  const rows=(result?.rows??[]).filter(r=>r.mode===mode&&r.actionable===false&&r.outcome==='NOT_TRACKED').sort((a,b)=>b.qualified_at.localeCompare(a.qualified_at)||(a.rank??Infinity)-(b.rank??Infinity)||a.key.localeCompare(b.key));
  return <div className="stepup-signal-content">
    <p className="stepup-next-message">Recorded underlying qualifications only. Not current watches, option fills or measured trade outcomes. New observations are retained for up to 90 calendar days. Missing older records cannot be recovered from this view.</p>
    {!enabled?<p role="status">Select an account and valid session.</p>:q.isError?<p role="status">Recorded history unavailable.</p>:q.isFetching&&!result?<p role="status">Loading recorded qualifications…</p>:null}
    {result?.capacity_reached&&<p role="status">History storage cap reached; later observations may be absent.</p>}
    {result?.reason&&result.reason!=='NO_RECORDED_QUALIFICATIONS'&&result.reason!=='NO_RECORDED_EVIDENCE'&&<p role="status">{result.reason}</p>}
    <div className="stepup-audit-heading"><strong>Recorded qualified signals</strong><span className="stepup-sub">{rows.length} · rank at observation</span></div>
    <div className="stepup-qualified-grid">{rows.map(r=><article className={"stepup-qualified-card"+(r.highlighted?" stepup-ranked-highlight":"")} key={r.observation_id}>
      <div className="stepup-qualified-head"><div><strong>{r.rank!=null&&<span className="stepup-rank">#{r.rank} </span>}{r.symbol}</strong><span className="stepup-sub">{r.key} · {r.sector??'Unclassified'}</span></div><strong className="stepup-watch-side" data-side={r.watch_side}>{r.watch_side} · Historical</strong></div>
      <div className="stepup-qualified-levels"><span>Observed underlying <strong>{px(r.ltp)}</strong></span><span>R/R <strong>{px(r.reward_risk)}</strong></span></div>
      <div className="stepup-qualified-levels"><span>Stop <strong>{px(r.stop)}</strong></span><span>Entry <strong>{px(r.entry)}</strong></span><span>Target <strong>{px(r.target)}</strong></span></div>
      <div className="stepup-qualified-detail">Recorded at {r.qualified_at.slice(11,19)} IST · Outcome not tracked</div>
    </article>)}</div>
    {result&&!rows.length&&<p className="stepup-empty">{result.audit?.length?"No qualified observations recorded for this mode; see stage audit below.":"No recorded qualification evidence. Missing records are not proof of zero signals."}</p>}
    <StepUpQualificationAudit key={day+mode} rows={result?.audit?.length?result.audit:undefined} mode={mode} historical capacity={result?.audit_capacity_reached}/>
  </div>;
}
