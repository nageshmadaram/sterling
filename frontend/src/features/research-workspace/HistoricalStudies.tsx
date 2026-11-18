import {useEffect,useMemo,useState} from 'react';
import {compareHistoricalFutures,historicalFuturesMetadataMatch,validHistoricalCandles} from './historicalAnalytics';
import {numberLabel as n,timeLabel as t,type HistoricalSnapshot} from './types';
function HistoricalPlot({title,points,selected,cadence}:{title:string;points:{x:number;y:number}[];selected?:number;cadence:number}){
 if(!points.length||points.some(p=>!Number.isFinite(p.x)||!Number.isFinite(p.y)))return <p>{title}: unavailable.</p>;
 const x0=points[0].x,x1=points.at(-1)!.x,min=Math.min(...points.map(p=>p.y)),max=Math.max(...points.map(p=>p.y));
 const x=(v:number)=>x1===x0?320:24+(v-x0)/(x1-x0)*592,y=(v:number)=>max===min?90:156-(v-min)/(max-min)*132;
 const chosen=points.find(p=>p.x===selected);
 return <figure><figcaption>{title}</figcaption><svg viewBox="0 0 640 180" role="img" aria-label={title}><path fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" vectorEffect="non-scaling-stroke" d={points.map((p,i)=>(i&&p.x-points[i-1].x===cadence?'L':'M')+x(p.x)+','+y(p.y)+'l0.01,0').join(' ')}/>{points.length===1&&<circle cx={x(points[0].x)} cy={y(points[0].y)} r="4" fill="currentColor"/>}{chosen&&<circle cx={x(chosen.x)} cy={y(chosen.y)} r="5" fill="currentColor"/>}</svg><p>{t(x0)} → {t(x1)} · {points.length} returned candles · range {n(min)}–{n(max)}</p></figure>;
}
export function HistoricalStudies({snapshot,candidates,selectedTime}:{snapshot:HistoricalSnapshot;candidates:HistoricalSnapshot[];selectedTime:number}){
 const [choice,setChoice]=useState(''),[page,setPage]=useState(0);
 useEffect(()=>{setChoice('');setPage(0);},[snapshot.id]);
 const comparisons=useMemo(()=>{
  if(!validHistoricalCandles(snapshot.candles))return [];
  const times=new Set(snapshot.candles.map(c=>c.asof_ms));
  return candidates.filter(c=>historicalFuturesMetadataMatch(snapshot,c)&&validHistoricalCandles(c.candles)&&c.candles.some(row=>times.has(row.asof_ms)));
 },[snapshot,candidates]);
 const chosen=comparisons.find(c=>c.id===choice);
 const comparison=useMemo(()=>chosen?compareHistoricalFutures(snapshot,chosen):null,[snapshot,chosen]);
 const cadence=({day:86400000,'5minute':300000,'15minute':900000,'60minute':3600000} as Record<string,number>)[snapshot.interval];
 if(!validHistoricalCandles(snapshot.candles))return <p role="alert">Historical chart data is invalid or unordered; no comparison is calculated.</p>;
 return <section aria-label="Historical contract analytics"><h4>Contract history charts</h4><p>Provider candle timestamps on the horizontal axis; gaps stay gaps. Close, volume and OI are recorded candle fields, with separate scales. Candle times are not independent OI-tick observation times or a live signal.</p>
  <HistoricalPlot title="Historical contract close" points={snapshot.candles.map(c=>({x:c.asof_ms,y:c.close}))} selected={selectedTime} cadence={cadence}/>
  <HistoricalPlot title="Historical contract open interest" points={snapshot.candles.map(c=>({x:c.asof_ms,y:c.oi}))} selected={selectedTime} cadence={cadence}/>
  <HistoricalPlot title="Historical contract candle volume" points={snapshot.candles.map(c=>({x:c.asof_ms,y:c.volume}))} selected={selectedTime} cadence={cadence}/>
  <details><summary>Compare historical futures expiries</summary><p>Requires two explicitly identified futures from the same broker, underlying, venue and interval with exactly matching candle timestamps. No interpolation, spot basis or annualized financing estimate. Re-fetch older records without verified contract type/expiry before comparing.</p>
  {!comparisons.length?<p>No compatible second futures history is loaded. Find another listed expiry, save its OI history, then load the relevant observations.</p>:<label>Second futures history<select aria-label="Second futures history" value={choice} onChange={e=>{setChoice(e.target.value);setPage(0);}}><option value="">Choose a matched futures history</option>{comparisons.map(c=><option key={c.id} value={c.id}>{c.contract} · {c.contract_expiry} · {c.from_date}–{c.to_date}</option>)}</select></label>}
  {chosen&&!comparison&&<p role="status">The selected histories have no admissible exact-time comparison.</p>}
  {comparison&&<><p role="status">Historical calendar comparison · near {comparison.near.contract} / {comparison.near.contract_expiry} · far {comparison.far.contract} / {comparison.far.contract_expiry} · {comparison.rows.length} exactly matched candles; {comparison.unmatchedNear} near and {comparison.unmatchedFar} far candles unmatched.</p><HistoricalPlot title="Historical far-minus-near calendar spread" points={comparison.rows.map(c=>({x:c.asof_ms,y:c.spread}))} cadence={cadence}/><p>Deferred OI share is far / (near + far) using the two reported OI values only. Units are provider-reported and not independently certified comparable. It does not establish positions rolled or migrated; zero total OI leaves the share unavailable.</p>
   <div className="research-table" role="region" aria-label="Historical futures comparison table scroll area" tabIndex={0}><table><caption>Exactly matched historical futures candles · page {page+1}</caption><thead><tr><th>Candle time</th><th>Near close / OI</th><th>Far close / OI</th><th>Far − near</th><th>Spread %</th><th>Deferred OI share %</th></tr></thead><tbody>{comparison.rows.slice(page*100,(page+1)*100).map(c=><tr key={c.asof_ms}><td>{t(c.asof_ms)}</td><td>{n(c.nearClose)} / {n(c.nearOi)}</td><td>{n(c.farClose)} / {n(c.farOi)}</td><td>{n(c.spread)}</td><td>{n(c.spreadPct)}</td><td>{n(c.deferredOiShare)}</td></tr>)}</tbody></table></div><div className="research-actions"><button disabled={page===0} onClick={()=>setPage(p=>p-1)}>Previous comparison rows</button><button disabled={(page+1)*100>=comparison.rows.length} onClick={()=>setPage(p=>p+1)}>Next comparison rows</button></div>
  </>}
  </details>
 </section>;
}
