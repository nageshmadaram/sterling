import React, {useState} from 'react';
import {useStepUpPaperHistory, type StepUpPaperCard} from '../../../hooks/useStepUp';

const fmt=(n: number | undefined)=>typeof n==='number'&&Number.isFinite(n)?n.toFixed(2):'—';

function PaperCard({card:c}:{card:StepUpPaperCard}) {
  const lo=Math.min(c.underlying_stop,c.underlying_target);
  const hi=Math.max(c.underlying_stop,c.underlying_target);
  const pos=hi>lo?Math.max(0,Math.min(100,(c.underlying_entry-lo)/(hi-lo)*100)):50;
  const left=c.side==='CE'?'#dc2626':'#16a34a';
  const right=c.side==='CE'?'#16a34a':'#dc2626';
  return <article className="stepup-panel" aria-label={c.symbol+' '+c.side+' paper signal'}>
    <div className="stepup-panel-head"><strong>{c.symbol} · {c.strike} {c.side} · {c.expiry}</strong>
      <strong>₹{fmt(c.entry_premium_proxy)}</strong></div>
    <div className="stepup-controls"><span className="stepup-abstain">Historical paper · {c.status==='PAPER_CLOSED'?'Closed':'Unresolved'}</span>
      <span>{c.entry_at.slice(11,19)} IST · Qty {c.quantity}</span></div>
    <div style={{padding:'12px'}}><small>Underlying levels (not option prices)</small>
      <div style={{display:'flex',justifyContent:'space-between',marginTop:8}}>
        <span>{c.side==='CE'?'SL':'Target'} {fmt(lo)}</span>
        <strong>Entry {fmt(c.underlying_entry)}</strong>
        <span>{c.side==='CE'?'Target':'SL'} {fmt(hi)}</span>
      </div>
      <div aria-hidden="true" style={{height:8,borderRadius:4,position:'relative',background:'linear-gradient(to right,'+left+' 0%,'+left+' '+pos+'%,'+right+' '+pos+'%,'+right+' 100%)'}}>
        <div style={{position:'absolute',left:pos+'%',height:14,width:2,top:-3,background:'currentColor'}}/>
      </div>
      <div className="stepup-controls"><span>Modeled risk ₹{fmt(c.modeled_premium_risk_inr)}</span>
        <span>Paper net {c.status==='PAPER_CLOSED'?'₹'+fmt(c.net_pnl):'Unresolved'}</span></div>
    </div>
  </article>;
}
export function StepUpPaperPane({sessionDate}:{sessionDate?:string}) {
  const [day,setDay]=useState(sessionDate ?? '');
  const [requested,setRequested]=useState(sessionDate ?? '');
  const q=useStepUpPaperHistory(requested,!!requested);
  const doc=q.data?.report;
  const valid=q.data?.session_date===requested && q.data?.live_execution===false && q.data?.actionable===false &&
    doc?.session_date===requested && doc?.research_only===true && doc?.live_execution===false && doc?.actionable===false;
  const rows=valid?(doc?.cards??[]).filter(c=>c.actual_fill===false&&c.actionable===false):[];
  return <section>
    <div className="stepup-controls"><label>Paper session <input className="stepup-input" type="date" value={day} onChange={e=>setDay(e.target.value)}/></label>
      <button className="stepup-btn" type="button" disabled={!day||q.isFetching} onClick={()=>{if(day===requested)void q.refetch();else setRequested(day);}}>Load paper history</button></div>
    <p className="stepup-next-message" role="status">{q.isFetching?'Loading paper history…':q.isError?'Paper history unavailable.':valid?'Historical quote-proxy research · not live signals':q.data?.reason==='PAPER_REPORT_NOT_PUBLISHED'?'No published report for this session.':'Select a completed session with a published report.'}</p>
    {valid&&!!doc?.capture_issues.length&&<p className="stepup-next-message">Incomplete capture qualification · not evidence of full-session outperformance.</p>}
    {rows.map(c=><PaperCard key={c.contract+c.entry_at} card={c}/>)}
    {valid&&!rows.length&&<p>No paper entries supported by this report.</p>}
  </section>;
}
