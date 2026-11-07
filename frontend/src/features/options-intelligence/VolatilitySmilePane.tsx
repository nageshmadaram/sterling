import {useMemo,useState} from 'react';
import {observedVolatilitySmile,smileLineSegments,type RawIvStrike} from './volatilitySmile';

const W=720,H=270,LEFT=58,RIGHT=22,TOP=25,BOTTOM=227;
const number=(value:number)=>new Intl.NumberFormat('en-IN',{maximumFractionDigits:2}).format(value);

/** Original Sterling, accessible option-chain IV strike-slice visualization.
 * Geometry is a view of returned data, not a fitted volatility surface.
 */
export function VolatilitySmilePane({rows,expiry}:{
  rows:readonly RawIvStrike[];expiry:string;
}){
  const smile=useMemo(()=>observedVolatilitySmile(rows),[rows]);
  const [selectedStrike,setSelectedStrike]=useState<number|null>(null);
  if(!smile)return <section className="options-lab-smile" aria-label="Volatility smile">
    <h3>Observed volatility smile</h3>
    <p role="status" className="options-lab-empty">No valid implied-volatility observations for this expiry. Missing or zero IV is not replaced with model values.</p>
  </section>;
  const span=Math.max(1,smile.maxStrike-smile.minStrike);
  const x=(strike:number)=>LEFT+(strike-smile.minStrike)/span*(W-LEFT-RIGHT);
  const y=(iv:number)=>BOTTOM-iv/Math.max(1,smile.maxIv)*(BOTTOM-TOP);
  const paths=[
    {side:'callIv' as const,name:'Call',color:'var(--lab-call,#4db8b2)'},
    {side:'putIv' as const,name:'Put',color:'var(--lab-put,#db8ca0)'},
  ];
  const selected=smile.rows.find(row=>row.strike===selectedStrike)??smile.rows[Math.floor(smile.rows.length/2)];
  return <section className="options-lab-smile" aria-label="Volatility smile">
    <header className="options-lab-smile-header">
      <div>
        <h3>Observed volatility smile</h3>
        <p>Expiry {expiry} · Reported annualised implied volatility by listed strike</p>
      </div>
      <div className="options-lab-smile-legend"><span>Call IV</span><span>Put IV</span></div>
    </header>
    <div className="options-lab-smile-visual">
      <svg viewBox={'0 0 '+W+' '+H} width="100%" role="img"
        aria-label={'Option-chain implied volatility percentage by strike. '+smile.callCount+' calls and '+smile.putCount+' puts with valid reported IV.'}>
        {[0,0.25,0.5,0.75,1].map(step=><g key={step}>
          <line x1={LEFT} x2={W-RIGHT} y1={y(step*smile.maxIv)} y2={y(step*smile.maxIv)}
            stroke="currentColor" opacity="0.13"/>
          <text x={LEFT-8} y={y(step*smile.maxIv)+4} textAnchor="end"
            fill="currentColor" opacity="0.75" fontSize="11">{(step*smile.maxIv).toFixed(0)}%</text>
        </g>)}
        <line x1={LEFT} x2={W-RIGHT} y1={BOTTOM} y2={BOTTOM} stroke="currentColor" opacity="0.3"/>
        {paths.map(path=><g key={path.name}>
          {smileLineSegments(smile.rows,path.side,x,y).map((d,i)=>
            <path key={i} d={d} fill="none" stroke={path.color} strokeWidth="2.5"
              strokeLinecap="round" strokeLinejoin="round"/>)}
          {smile.rows.filter(row=>row[path.side]!==null).map(row=>
            <circle key={row.strike} cx={x(row.strike)} cy={y(row[path.side]!)}
              r={selected.strike===row.strike?5:3} fill={path.color} strokeWidth="0">
              <title>{path.name} IV {row[path.side]!.toFixed(2)}%, strike {number(row.strike)}</title>
            </circle>)}
        </g>)}
        <text x={LEFT} y={H-13} fill="currentColor" fontSize="11">{number(smile.minStrike)}</text>
        <text x={W-RIGHT} y={H-13} textAnchor="end" fill="currentColor" fontSize="11">{number(smile.maxStrike)}</text>
        <text x={W/2} y={H-13} textAnchor="middle" fill="currentColor" fontSize="11" opacity="0.7">Strike</text>
      </svg>
    </div>
    <div className="options-lab-smile-inspector">
      <label>Inspect strike
        <select aria-label="IV inspect strike" value={selected.strike}
          onChange={event=>setSelectedStrike(Number(event.target.value))}>
          {smile.rows.map(row=><option key={row.strike} value={row.strike}>{number(row.strike)}</option>)}
        </select>
      </label>
      <div><small>Call IV</small><strong>{selected.callIv===null?'Unavailable':selected.callIv.toFixed(2)+'%'}</strong></div>
      <div><small>Put IV</small><strong>{selected.putIv===null?'Unavailable':selected.putIv.toFixed(2)+'%'}</strong></div>
    </div>
    <p className="options-lab-note">
      {smile.callCount} call and {smile.putCount} put IV observations; {smile.unavailable} strikes have no valid IV on either side.
      Lines break at missing strikes. No IV interpolation, fitted smile, proprietary dataset, forward estimate,
      risk-free-rate assumption or model-inferred quote is used. Values are from the authenticated
      option-chain response and are not independently verified exchange observations.
    </p>
  </section>;
}
