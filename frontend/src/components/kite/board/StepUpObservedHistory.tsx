import React,{useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {useKiteStatus} from '../../../hooks/useKite';
import {useIsSimulation} from '../../../store/useViewStore';
import {api} from '../../../utils/api';
import './StepUpQualifiedPane.css';

type Row={observation_id:string;mode:'unified'|'sectoral';key:string;symbol:string;sector:string|null;watch_side:'CE'|'PE';ltp:number;entry:number;stop:number;target:number;reward_risk:number;qualified_at:string;received_at:string;actionable:false;outcome:'NOT_TRACKED'};
type History={session_date:string;rows:Row[];reason:string|null;live_execution:false;research_only:true;active_state_restorable:false;capacity_reached:boolean};
const dateIst=(offset=0)=>new Date(Date.now()+330*60000+offset*86400000).toISOString().slice(0,10);
const px=(v:number)=>Number.isFinite(v)?v.toFixed(2):'—';
export function StepUpObservedHistory(){
  const broker=useKiteStatus();
  const sim=useIsSimulation();
  const account=(broker.data as {account_id?:string|null}|undefined)?.account_id??'';
  const [day,setDay]=useState(dateIst());
  const [mode,setMode]=useState<'unified'|'sectoral'>('unified');
  const enabled=!sim&&!!account&&day>=dateIst(-6)&&day<=dateIst();
  const q=useQuery<History>({queryKey:['stepup-observed-history',account,day],
    queryFn:({signal})=>api.get<History>('/api/v1/stepup/next-observed-history?'+new URLSearchParams({account_id:account,session_date:day}),{signal}),
    enabled,retry:false,refetchInterval:day===dateIst()?30000:false,gcTime:0});
  const result=enabled&&!q.isError&&q.data?.session_date===day&&q.data.research_only===true&&q.data.live_execution===false&&q.data.active_state_restorable===false?q.data:undefined;
  const rows=(result?.rows??[]).filter(r=>r.mode===mode&&r.actionable===false&&r.outcome==='NOT_TRACKED').sort((a,b)=>b.qualified_at.localeCompare(a.qualified_at));
  return <div className="stepup-panel">
    <div className="stepup-controls">
      <label>Session <input className="stepup-input" type="date" min={dateIst(-6)} max={dateIst()} value={day} onChange={e=>setDay(e.target.value)}/></label>
      <button type="button" className="stepup-btn" aria-pressed={mode==='unified'} onClick={()=>setMode('unified')}>Unified</button>
      <button type="button" className="stepup-btn" aria-pressed={mode==='sectoral'} onClick={()=>setMode('sectoral')}>Sectoral</button>
    </div>
    <p className="stepup-next-message">Recorded underlying qualifications only. Not current watches, option fills or measured trade outcomes. History is retained for seven calendar days.</p>
    {!enabled?<p role="status">Select an account and valid session.</p>:q.isError?<p role="status">Recorded history unavailable.</p>:q.isFetching&&!result?<p role="status">Loading recorded qualifications…</p>:null}
    {result?.capacity_reached&&<p role="status">History storage cap reached; later observations may be absent.</p>}
    {result?.reason&&result.reason!=='NO_RECORDED_QUALIFICATIONS'&&<p role="status">{result.reason}</p>}
    <div className="stepup-qualified-grid">{rows.map(r=><article className="stepup-qualified-card" key={r.observation_id}>
      <div className="stepup-qualified-head"><div><strong>{r.symbol}</strong><span className="stepup-sub">{r.key} · {r.sector??'Unclassified'}</span></div><strong className={r.watch_side==='CE'?'stepup-cell-buy':'stepup-cell-sell'}>{r.watch_side} · Historical</strong></div>
      <div className="stepup-qualified-levels"><span>Observed underlying <strong>{px(r.ltp)}</strong></span><span>R/R <strong>{px(r.reward_risk)}</strong></span></div>
      <div className="stepup-qualified-levels"><span>Stop <strong>{px(r.stop)}</strong></span><span>Entry <strong>{px(r.entry)}</strong></span><span>Target <strong>{px(r.target)}</strong></span></div>
      <div className="stepup-qualified-detail">Recorded at {r.qualified_at.slice(11,19)} IST · Outcome not tracked</div>
    </article>)}</div>
    {result&&!rows.length&&<p className="stepup-empty">No recorded qualifications for this mode. Missing records are not proof of zero signals.</p>}
  </div>;
}
