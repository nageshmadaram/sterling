import type {History} from './pcrPositioningHistory';
import {summarizeHistory} from './pcrPositioningHistory';
import {analyzeVisibleChain} from './model';

const fmt=(n:number|null)=>n===null?'Unavailable':n.toLocaleString('en-IN',{maximumFractionDigits:4});
export function PcrPositioning({history,available}:{history:History;available:boolean}){
  const summary=available?summarizeHistory(history):null;
  const points=available?history.frames.flatMap(f=>{
    const m=analyzeVisibleChain(f.rows.map(r=>({strike:r.strike,call:{oi:r.call.oi},put:{oi:r.put.oi}})));
    return m?.pcr===null||m?.pcr===undefined?[]:[{t:f.sourceTime,v:m.pcr}];
  }):[];
  const low=points.length?Math.min(...points.map(p=>p.v)):0, high=points.length?Math.max(...points.map(p=>p.v)):0;
  const span=points.length>1?points[points.length-1].t-points[0].t:0;
  const path=points.map(p=>((p.t-points[0].t)/Math.max(1,span)*300+10)+','+(90-(p.v-low)/Math.max(high-low,1e-9)*75)).join(' ');
  return <section className="pcr-coverage" aria-label="PCR positioning timeline">
    <h3>Positioning timeline</h3>
    <p>{available?history.reason:'Current snapshot unavailable. Prior observations hidden.'} · {available?history.frames.length:0} admitted snapshots · session memory only</p>
    {points.length>1&&<><svg viewBox="0 0 320 105" role="img" aria-label="Visible-strike OI PCR over source time"><polyline points={path} fill="none" stroke="currentColor" strokeWidth="2"/></svg><p>Visible PCR range {fmt(low)}–{fmt(high)}. Missing ratios omitted; not a continuous tick chart.</p></>}
    {summary?<><dl>
      <div><dt>PCR velocity / minute</dt><dd>{fmt(summary.velocity)}</dd></div>
      <div><dt>PCR acceleration / minute²</dt><dd>{fmt(summary.acceleration)}</dd></div>
      <div><dt>Call concentration shift</dt><dd>{fmt(summary.callWallShift)}</dd></div>
      <div><dt>Put concentration shift</dt><dd>{fmt(summary.putWallShift)}</dd></div>
      <div><dt>Interval volume PCR</dt><dd>{fmt(summary.intervalVolumePcr)}</dd></div>
      <div><dt>Interval (seconds)</dt><dd>{fmt(summary.intervalSeconds)}</dd></div>
      <div><dt>Aligned spot return (%)</dt><dd>{fmt(summary.spotReturn)}</dd></div>
    </dl><div className="pcr-coverage-scroll"><table><caption>Strike changes between the latest two admitted observations</caption><thead><tr><th scope="col">Strike</th><th scope="col">CE ΔOI</th><th scope="col">PE ΔOI</th><th scope="col">CE behavior</th><th scope="col">PE behavior</th></tr></thead><tbody>{summary.rows.map(r=><tr key={r.strike}><th scope="row">{r.strike}</th><td>{fmt(r.callDelta)}</td><td>{fmt(r.putDelta)}</td><td>{r.callState}</td><td>{r.putState}</td></tr>)}</tbody></table></div></>:<p role="status">At least two aligned, distinct snapshots with identical contracts are required.</p>}
    <p>Concentration shifts do not establish that positions moved between strikes. Premium/OI combinations do not identify writers, buyers or underlying direction. No validated signal is generated.</p>
  </section>;
}
