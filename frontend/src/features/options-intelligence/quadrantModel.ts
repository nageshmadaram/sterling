/**
 * Original Sterling data-to-coordinate mapping for a price/OI quadrant diagram.
 * This is a descriptive 2-variable plot, not a signal, prediction or trade engine.
 */
export type FlowPlotInput={
  key:string;
  name:string;
  pricePct:number;
  oiPct:number|null;
  state:string;
};
export type FlowPlotPoint=FlowPlotInput & {x:number;y:number;oiPct:number};
export function projectFlowQuadrants(rows:readonly FlowPlotInput[]):{
  points:FlowPlotPoint[];
  priceScale:number;
  oiScale:number;
}{
  const valid=rows.filter((r):r is FlowPlotInput & {oiPct:number} =>
    !!r && typeof r.key==='string' && r.key.length>0 &&
    Number.isFinite(r.pricePct) && typeof r.oiPct==='number' && Number.isFinite(r.oiPct));
  const priceScale=Math.max(0.1,...valid.map(r=>Math.abs(r.pricePct)));
  const oiScale=Math.max(0.1,...valid.map(r=>Math.abs(r.oiPct)));
  const points=valid.map(row=>({
    ...row,
    x:320+(row.pricePct/priceScale)*248,
    y:170-(row.oiPct/oiScale)*126,
  }));
  return {points,priceScale,oiScale};
}
