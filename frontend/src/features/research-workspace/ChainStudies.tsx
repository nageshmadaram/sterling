import {memo,useMemo,useState} from 'react';
import {indexPremiumQuotes,expirationMs,maxPainCurve,optionChanges,volumeActivity,type ChainSnapshot} from './chainAnalytics';
import {numberLabel as n,timeLabel as t,type Expiry} from './types';
import {ExposureStudies} from './ExposureStudies';
import {analyzeVisibleChain} from '../options-intelligence/model';

export function ChainStudies({snapshot,previous,earlier,expiry,onHistory}:{snapshot:ChainSnapshot;previous?:ChainSnapshot;earlier?:ChainSnapshot;expiry:Expiry;onHistory:(side:'call'|'put',strike:number)=>void}){
  const [focus,setFocus]=useState('all'),[width,setWidth]=useState('5');
  const [putStrike,setPutStrike]=useState(''),[callStrike,setCallStrike]=useState('');
  const [minimumMove,setMinimumMove]=useState(''),[volumeMultiple,setVolumeMultiple]=useState('');
  const metrics=analyzeVisibleChain(expiry.rows.map(r=>({strike:r.strike,call:{oi:r.call_oi},put:{oi:r.put_oi}})));
  const nearest=expiry.rows.reduce((a,b)=>Math.abs(a.strike-snapshot.spot)<=Math.abs(b.strike-snapshot.spot)?a:b,expiry.rows[0]);
  const atmIndex=expiry.rows.indexOf(nearest),radius=Number(width);
  const rows=focus==='atm'?expiry.rows.slice(Math.max(0,atmIndex-radius),atmIndex+radius+1):expiry.rows;
  const put=expiry.rows.some(r=>r.strike===Number(putStrike))?Number(putStrike):nearest.strike;
  const call=expiry.rows.some(r=>r.strike===Number(callStrike))?Number(callStrike):nearest.strike;
  const premium = useMemo(() => indexPremiumQuotes(expiry.rows), [expiry.rows]);
  const price = premium(put, call);
  const straddles = useMemo(() => expiry.rows.flatMap(({strike}) => {
    const y = premium(strike, strike);
    return y === null ? [] : [{x: strike, y}];
  }), [expiry.rows, premium]);
  const strangles = useMemo(() => expiry.rows.flatMap(({strike}) => {
    if (strike <= put) return [];
    const y = premium(put, strike);
    return y === null ? [] : [{x: strike, y}];
  }), [expiry.rows, put, premium]);
  const changes=optionChanges(previous,snapshot,expiry.expiry);
  const spikes=volumeActivity(earlier,previous,snapshot,expiry.expiry);
  const cutoff=expirationMs(expiry.expiry),remaining=(cutoff-snapshot.asof_ms)/60000;
  const isExpiryDay=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata'}).format(new Date(snapshot.asof_ms))===new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata'}).format(new Date(cutoff));
  const filtered=changes.filter(r=>!minimumMove.trim()||(Number.isFinite(Number(minimumMove))&&Number(minimumMove)>=0&&Math.abs(r.pricePct)>=Number(minimumMove)));
  return <section aria-label="Chain and OI studies">
    <h4>Chain &amp; OI studies</h4><p>All studies use returned strikes only. The recorded data remains historical; capture again for a current observation. LB/SB/SC/LU are price/OI descriptions, not identification of who bought or sold.</p>
    <div className="research-controls"><label>Strike focus<select value={focus} onChange={e=>setFocus(e.target.value)}><option value="all">All returned strikes</option><option value="atm">Around ATM</option></select></label><label>Strikes on each side<input type="number" min="1" max="30" value={width} onChange={e=>setWidth(String(Math.max(1,Math.min(30,Number(e.target.value)||1))))}/></label></div>
    <p>Recorded spot {n(snapshot.spot)} · nearest returned ATM strike {n(nearest.strike)} · {rows.length}/{expiry.rows.length} strikes shown.</p>
    <dl className="research-chain-metrics" aria-label="Captured OI walls"><div><dt>Call OI wall · returned strikes</dt><dd>{n(metrics?.callWall)}</dd></div><div><dt>Put OI wall · returned strikes</dt><dd>{n(metrics?.putWall)}</dd></div><div><dt>Returned-strike PCR</dt><dd>{n(metrics?.pcr)}</dd></div></dl><p>OI walls identify the highest reported open interest among returned strikes, choosing the lowest strike on a tie. They are not confirmed support, resistance or dealer positions.</p>
    <div className="research-table" role="region" aria-label="Option contracts table scroll area" tabIndex={0}><table><caption>Option contracts and captured observations</caption><thead><tr><th>Strike</th><th>Call price / volume</th><th>Call OI</th><th>Put price / volume</th><th>Put OI</th><th>Contract history</th></tr></thead><tbody>{rows.map(row=><tr key={row.strike}><td>{n(row.strike)}{row.strike===nearest.strike?' · ATM':''}</td><td>{n(row.call_price)} / {n(row.call_volume)}</td><td>{n(row.call_oi)}</td><td>{n(row.put_price)} / {n(row.put_volume)}</td><td>{n(row.put_oi)}</td><td><button disabled={!row.call_token} onClick={()=>onHistory('call',row.strike)}>Call {n(row.strike)} history</button><button disabled={!row.put_token} onClick={()=>onHistory('put',row.strike)}>Put {n(row.strike)} history</button></td></tr>)}</tbody></table></div>
    <PayoutStudy rows={expiry.rows} pcr={expiry.pcr}/>
    <details><summary>Expiry-day / 0DTE desk</summary><p>{isExpiryDay?'Recorded on its expiry day.':'This is not an expiry-day observation.'} Time from the captured quote to the research 15:30IST cutoff: {remaining>0?n(remaining)+' minutes':'Expired under this convention'}. The clock convention is not independent exchange settlement certification.</p><p>Use the recorded ATM, OI walls, PCR, straddle premiums and timestamp checks here. No execution shortcuts, default trade sizes or automatic orders are provided.</p></details>
    <details><summary>Straddles and strangles</summary><p>Observed premium sums, not executable spreads: selected quotes may differ in time. No fill, liquidity or profitability is implied.</p><label>Put strike<select value={put} onChange={e=>setPutStrike(e.target.value)}>{expiry.rows.map(r=><option key={r.strike}>{r.strike}</option>)}</select></label><label>Call strike<select value={call} onChange={e=>setCallStrike(e.target.value)}>{expiry.rows.map(r=><option key={r.strike}>{r.strike}</option>)}</select></label><p>{put===call?'Straddle':put<call?'Strangle':'Invalid strike ordering'} premium sum: {n(price)}</p><PremiumPlot title="Recorded straddle premium by listed strike" points={straddles}/><PremiumPlot title={'Recorded strangle premium by call strike · fixed put '+n(put)} points={strangles}/></details>
    <details><summary>OI build-up scanner and derived flow tape</summary><p>Two consecutive same-contract observations within the same India session are required. Missing or unchanged source times have no classification. This is not trade-by-trade, aggressor-side or institutional flow.</p><label>Minimum absolute price change (%)<input type="number" min="0" step="any" value={minimumMove} onChange={e=>setMinimumMove(e.target.value)}/></label>{!filtered.length?<p>No comparable price/OI changes in this scope.</p>:<div className="research-table" role="region" aria-label="Derived observation changes table scroll area" tabIndex={0}><table><caption>Derived observation changes · {t(snapshot.asof_ms)}</caption><thead><tr><th>Contract</th><th>State</th><th>Price %</th><th>OI change</th><th>OI %</th></tr></thead><tbody>{filtered.map(row=><tr key={row.contract}><td>{row.contract}</td><td>{({'long build-up':'LB','short build-up':'SB','short covering':'SC','long unwinding':'LU','indeterminate':'Indeterminate'})[row.state]} · {row.state}</td><td>{n(row.pricePct)}</td><td>{n(row.oiChange)}</td><td>{n(row.oiPct)}</td></tr>)}</tbody></table></div>}</details>
    <details><summary>Volume spikes and unusual-activity screen</summary><p>Requires three same-session captures with adjacent intervals within 10% duration and at most 5minutes each. Compare new interval volume against the prior interval. A high ratio does not identify institutional activity.</p><label>Minimum interval-volume multiple<input type="number" min="0" step="any" value={volumeMultiple} onChange={e=>setVolumeMultiple(e.target.value)}/></label><ul>{spikes.filter(r=>!volumeMultiple.trim()||(Number(volumeMultiple)>=0&&r.multiple>=Number(volumeMultiple))).map(r=><li key={r.contract}>{r.contract}: interval volume {n(r.intervalVolume)} vs {n(r.previousIntervalVolume)}, {n(r.multiple)}×</li>)}</ul>{!spikes.length&&<p>No valid comparable interval-volume observations.</p>}</details>
    <ExposureStudies key={snapshot.id+expiry.expiry} snapshot={snapshot} expiry={expiry}/>
  </section>;
}

const PayoutStudy = memo(function PayoutStudy({rows, pcr}: Pick<Expiry, 'rows' | 'pcr'>) {
  const curve = maxPainCurve(rows);
  const minimum = Math.min(...curve.map(point => point.weightedIntrinsic));
  return <details><summary>Max-pain curve and PCR</summary><p>PCR {n(pcr)} · minimum OI-weighted intrinsic at returned candidates: {curve.filter(p=>p.weightedIntrinsic===minimum).map(p=>n(p.strike)).join(', ')||'Unavailable'}. This is not a forecast or a rupee liability estimate; provider OI units are not assumed.</p><StudyPlot title="OI-weighted intrinsic at candidate settlement strikes" points={curve.map(p=>({x:p.strike,y:p.weightedIntrinsic}))}/></details>;
});

export function StudyPlot({points,title}:{points:{x:number;y:number}[];title:string}){
  if(!points.length)return <p>{title}: unavailable.</p>;
  const low=Math.min(...points.map(p=>p.x)),high=Math.max(...points.map(p=>p.x)),min=Math.min(0,...points.map(p=>p.y)),max=Math.max(1,...points.map(p=>p.y));
  return <figure><figcaption>{title}</figcaption><svg viewBox="0 0 640 180" role="img" aria-label={title+'; discrete observed or calculated points'}><line x1="16" y1={160-(0-min)/(max-min)*140} x2="624" y2={160-(0-min)/(max-min)*140} stroke="currentColor"/>{points.map((p,i)=><circle key={i} cx={16+(p.x-low)/Math.max(1,high-low)*608} cy={160-(p.y-min)/(max-min)*140} r="3" fill="currentColor" stroke="currentColor" strokeWidth="1.5" vectorEffect="non-scaling-stroke"><title>{n(p.x)}: {n(p.y)}</title></circle>)}</svg><p>Horizontal {n(low)}–{n(high)} · vertical {n(min)}–{n(max)}</p></figure>;
}

const PremiumPlot = memo(StudyPlot);
