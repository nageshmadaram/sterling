import {useMemo} from 'react';
import {projectFlowQuadrants,type FlowPlotInput} from './quadrantModel';

/**
 * Independent SVG overview. Every plotted point comes from two validated
 * broker-timestamped futures observations; the point labels are heuristics.
 */
export function FlowQuadrantChart({rows,selected,onSelect}:{
  rows:readonly FlowPlotInput[];
  selected:string|null;
  onSelect:(key:string)=>void;
}){
  const geometry=useMemo(()=>projectFlowQuadrants(rows),[rows]);
  if(!geometry.points.length)return <p className="options-lab-note">No comparable price/OI observations available for this plot.</p>;
  return <section className="options-flow-quadrants" aria-label="Price and open-interest quadrant explorer">
    <h3>Price × open interest <small>Bounded relative scale · verified source timestamps only</small></h3>
    <div className="options-flow-quadrants-scroll">
      <svg viewBox="0 0 640 350" role="group" aria-label="Price change on horizontal axis and open-interest change on vertical axis; select a plotted instrument to focus its table row">
        <rect x="38" y="20" width="282" height="150" className="options-quadrant-region" data-state="short build-up"/>
        <rect x="320" y="20" width="282" height="150" className="options-quadrant-region" data-state="long build-up"/>
        <rect x="38" y="170" width="282" height="150" className="options-quadrant-region" data-state="long unwinding"/>
        <rect x="320" y="170" width="282" height="150" className="options-quadrant-region" data-state="short covering"/>
        <line x1="38" y1="170" x2="602" y2="170" className="options-quadrant-axis"/>
        <line x1="320" y1="20" x2="320" y2="320" className="options-quadrant-axis"/>
        <text x="52" y="37" className="options-quadrant-label">SHORT BUILD-UP</text>
        <text x="588" y="37" textAnchor="end" className="options-quadrant-label">LONG BUILD-UP</text>
        <text x="52" y="306" className="options-quadrant-label">LONG UNWINDING</text>
        <text x="588" y="306" textAnchor="end" className="options-quadrant-label">SHORT COVERING</text>
        <text x="320" y="340" textAnchor="middle" className="options-quadrant-caption">Futures price change (− / +)</text>
        <text x="15" y="175" textAnchor="middle" className="options-quadrant-caption" transform="rotate(-90 15 175)">Futures OI change (+ / −)</text>
        {geometry.points.map(point=><g
          key={point.key}
          role="button"
          tabIndex={0}
          aria-label={point.name+', price '+point.pricePct.toFixed(2)+' percent, OI '+point.oiPct.toFixed(2)+' percent, '+point.state}
          data-selected={selected===point.key}
          onClick={()=>onSelect(point.key)}
          onKeyDown={event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();onSelect(point.key);}}}
          className="options-quadrant-point"
          data-state={point.state}>
          <circle cx={point.x} cy={point.y} r={selected===point.key?10:7}/>
          <title>{point.name}: price {point.pricePct.toFixed(2)}%, OI {point.oiPct.toFixed(2)}% · {point.state}</title>
        </g>)}
      </svg>
    </div>
    <p className="options-lab-note">Horizontal axis = futures price percentage change; vertical axis = futures open-interest percentage change. Both scales are symmetric but independently normalized to the observations in this batch; distance does not represent probability or signal strength. Use the table for exact values.</p>
  </section>;
}
