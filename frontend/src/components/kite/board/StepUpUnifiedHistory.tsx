import React, {useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {useKiteStatus} from '../../../hooks/useKite';
import {useIsSimulation} from '../../../store/useViewStore';
import {api} from '../../../utils/api';

type Lane = {closed_trades:number;unresolved_positions:number;net_closed_pnl:number;complete_net_pnl:number|null;net_expectancy:number|null;profit_factor:number|null;win_rate:number|null;complete_mark_drawdown:number|null;observed_mark_drawdown:number|null;missing_mark_frames:number;peak_cash_committed:number;slippage_bps:number};
type Coverage = {candidate_observations:number;fresh_candidate_observations:number;paired_candidate_observations:number;reference_observations:number;ready_reference_observations:number;invalid_option_depth:number;sector_mapping_coverage:number|null;option_sides:Record<'CE'|'PE',{requested:number;missing:number;invalid_depth:number}>};
type Report = {signal_source?:'original'|'experimental';ticker_seeded?:number;ticker_supported?:number;ticker_blocked_frames?:number;coverage:Coverage;requested_option_quotes:number;day:string;frames:number;missing_required_option_quotes:number;capture_issues:string[];policies:Record<string,Lane>;source_commit:string;live_execution:false;promotion_eligible:false};
type Response = {session_date:string;reason:string|null;report:Report|null;live_execution:false;actionable:false};
const fmt=(v:number|null|undefined)=>typeof v==='number'&&Number.isFinite(v)?v.toFixed(2):'—';
export function StepUpUnifiedHistory({sessionDate}:{sessionDate:string}) {
  const broker=useKiteStatus();
  const sim=useIsSimulation();
  const id=(broker.data as {account_id?:string|null}|undefined)?.account_id??'';
  const [day,setDay]=useState(sessionDate);
  const [requested,setRequested]=useState(sessionDate);
  const q=useQuery<Response>({queryKey:['stepup-unified-history',id,requested,sim],
    enabled:!!id&&!sim&&!!requested,retry:false,gcTime:0,refetchOnWindowFocus:false,
    queryFn:({signal})=>{
      if(!id||sim||!requested)throw new Error('Real account required');
      return api.get<Response>('/api/v1/stepup/unified-history?'+new URLSearchParams({account_id:id,session_date:requested}),{signal});
    }});
  const report=!sim&&!q.isError&&q.data?.session_date===requested&&q.data.live_execution===false&&q.data.actionable===false&&q.data.report?.promotion_eligible===false?q.data.report:null;
  const ratio=(n:number,d:number)=>d>0?`${(100*n/d).toFixed(1)}% (${n}/${d})`:'Unavailable';
  return <div className="stepup-panel">
    <div className="stepup-panel-head"><span className="stepup-panel-title">UNIFIED · RESEARCH RESULTS</span></div>
    <p className="stepup-next-message">Completed, operator-published paper research only. Net results use observed depth proxies and modeled charges. No actual fills or live authorization.</p>
    <div className="stepup-controls"><label>Session <input type="date" className="stepup-input" max={sessionDate} value={day} onChange={e=>setDay(e.target.value)}/></label>
      <button type="button" className="stepup-btn" disabled={!id||sim||!day||q.isFetching} onClick={()=>day===requested?void q.refetch():setRequested(day)}>Load results</button></div>
    <p role="status">{!id||sim?'Real broker account required.':q.isError?'Report unavailable.':q.isFetching?'Loading…':q.data?.reason??(report?'Recorded paper results':'No published report.')}</p>
    {report&&<><div className="stepup-next-metrics"><div><span>Signal source</span><strong>{report.signal_source==='original'?'Original ticker':'Experimental snapshot'}</strong></div><div><span>Frames</span><strong>{report.frames}</strong></div><div><span>Missing required quotes</span><strong>{report.missing_required_option_quotes}</strong></div><div><span>Source revision</span><strong>{report.source_commit.slice(0,12)}</strong></div></div>
      <div className="stepup-next-metrics">
      <div><span>Fresh candidate observations</span><strong>{ratio(report.coverage.fresh_candidate_observations,report.coverage.candidate_observations)}</strong></div>
      <div><span>Paired contract coverage</span><strong>{ratio(report.coverage.paired_candidate_observations,report.coverage.fresh_candidate_observations)}</strong></div>
      <div><span>Ready breadth observations</span><strong>{ratio(report.coverage.ready_reference_observations,report.coverage.reference_observations)}</strong></div>
      {(['CE','PE'] as const).map(side=>{const r=report.coverage.option_sides[side];return <div key={side}><span>{side} usable quote depth</span><strong>{ratio(r.requested-r.missing-r.invalid_depth,r.requested)}</strong></div>})}
      </div>
      <p role="status">{report.signal_source==='original'?`Opening ticker coverage: ${report.ticker_seeded??0}/${report.ticker_supported??0}; blocked frames: ${report.ticker_blocked_frames??0}. `:'Experimental signal generator; not the original ticker strategy. '}{report.capture_issues.length?report.capture_issues.join(' · '):'No listed capture issues; not proof of complete market coverage or profitability.'}</p>
      <div className="stepup-table-wrap"><table className="stepup-table"><thead><tr><th>Policy</th><th>Slippage (bps/side)</th><th>Closed / unresolved</th><th>Closed net ₹</th><th>Complete net ₹</th><th>Expectancy ₹</th><th>Win %</th><th>Profit factor</th><th>Observed mark DD ₹</th><th>Missing marks</th><th>Peak cash ₹</th></tr></thead>
      <tbody>{Object.entries(report.policies).map(([name,r])=><tr key={name}><td>{name}</td><td>{r.slippage_bps}</td><td>{r.closed_trades} / {r.unresolved_positions}</td><td>{fmt(r.net_closed_pnl)}</td><td>{fmt(r.complete_net_pnl)}</td><td>{fmt(r.net_expectancy)}</td><td>{r.win_rate==null?'—':fmt(100*r.win_rate)}</td><td>{fmt(r.profit_factor)}</td><td>{fmt(r.observed_mark_drawdown)}{r.complete_mark_drawdown==null?' (partial)':''}</td><td>{r.missing_mark_frames}</td><td>{fmt(r.peak_cash_committed)}</td></tr>)}</tbody></table></div></>}
  </div>;
}
