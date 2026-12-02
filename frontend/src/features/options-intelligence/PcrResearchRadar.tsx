import {useMemo,useState} from 'react';
import type {ResearchOptionChain} from '../../hooks/useKiteResearchOptionChain';
import {closestStrike,comparePcr,observePcr,volumePcr,type PcrObservation} from './pcrResearchModel';
import {adaptKitePcr} from './kitePcrAdapter';
import {PcrDataCoverage} from './PcrDataCoverage';
import './pcrResearchRadar.css';

const modes=['All','Scalp','Intraday','BTST','Expiry','Dual'] as const;
type Mode=typeof modes[number];
const fmt=(n:number|null)=>n===null?'Unavailable':n.toLocaleString('en-IN',{maximumFractionDigits:2});
const money=(n:number|null)=>n===null?'Unavailable':'₹'+n.toFixed(2);
const time=(n:number)=>new Date(n).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',dateStyle:'short',timeStyle:'medium'});

export function PcrResearchRadar({chain,expiry,marketDate}:{chain?:ResearchOptionChain;expiry:string;marketDate:string}){
  const [mode,setMode]=useState<Mode>('All');
  const [tab,setTab]=useState<'signals'|'coverage'>('signals');
  const [baseline,setBaseline]=useState<PcrObservation|null>(null);
  const snapshot=useMemo(()=>adaptKitePcr(chain,expiry),[chain,expiry]);
  const observation=useMemo(()=>observePcr(snapshot),[snapshot]);
  const comparison=baseline&&observation?comparePcr(baseline,observation):null;
  const near=observation?closestStrike(observation):null;
  const volumeRatio=volumePcr(observation);
  // Do not carry a prior observation onto an expired or unavailable chain.
  const eligible=observation&&expiry>=marketDate;
  const showDual=Boolean(eligible&&expiry===marketDate&&
    (observation.underlying.toUpperCase().replace(/^(NSE|BSE):/,'')==='NIFTY'||
     observation.underlying.toUpperCase().replace(/^(NSE|BSE):/,'')==='NIFTY 50'||
     observation.underlying.toUpperCase().replace(/^(NSE|BSE):/,'')==='SENSEX'));
  const cards=near&&eligible?[
    {key:'CE',title:near.strike+' CE',premium:near.call.premium,oi:near.call.oi,iv:near.call.iv,bid:near.call.bid,ask:near.call.ask,volume:near.call.volume},
    {key:'PE',title:near.strike+' PE',premium:near.put.premium,oi:near.put.oi,iv:near.put.iv,bid:near.put.bid,ask:near.put.ask,volume:near.put.volume},
  ]:[];
  return <section className="pcr-radar" aria-label="PCR opportunity radar">
    <header><div><h3>Opportunity radar</h3><p>Research only · selected underlying and expiry</p></div><span className="pcr-radar-count">0 qualified</span></header>
    <nav aria-label="PCR workspace views"><button type="button" aria-pressed={tab==='signals'} onClick={()=>setTab('signals')}>Signals</button><button type="button" aria-pressed={tab==='coverage'} onClick={()=>setTab('coverage')}>Data coverage</button></nav>
    {tab==='coverage'?<PcrDataCoverage snapshot={snapshot} baseline={baseline}/>:<>
    <nav aria-label="PCR signal horizons">{modes.map(item=><button key={item} type="button" aria-pressed={mode===item} onClick={()=>setMode(item)}>{item}</button>)}</nav>
    <p role="status" className="pcr-radar-status">No validated {mode==='All'?'PCR':mode} signals. Entry, stop and target require executable quotes and independently validated evidence.</p>
    {eligible&&observation?<><div className="pcr-radar-capture">
      <div><strong>Positioning observations</strong><p>Oldest option quote: {time(observation.sourceTime)} IST</p></div>
      <button type="button" onClick={()=>setBaseline(observation)}>{baseline?'Replace comparison baseline':'Capture comparison baseline'}</button>
      {baseline&&<button type="button" onClick={()=>setBaseline(null)}>Clear</button>}
    </div>
    <p>Session volume PCR: {fmt(volumeRatio)} · returned contracts only</p>
    {baseline&&<div className="pcr-radar-comparison">
      <p>Baseline oldest quote: {time(baseline.sourceTime)} IST</p>
      {comparison?<><dl>
        <div><dt>CE net additions</dt><dd>{fmt(comparison.callAdds)}</dd></div>
        <div><dt>PE net additions</dt><dd>{fmt(comparison.putAdds)}</dd></div>
        <div><dt>CE net reductions</dt><dd>{fmt(comparison.callReductions)}</dd></div>
        <div><dt>PE net reductions</dt><dd>{fmt(comparison.putReductions)}</dd></div>
        <div><dt>Addition imbalance</dt><dd>{fmt(comparison.addImbalance)}</dd></div>
        <div><dt>Reduction imbalance</dt><dd>{fmt(comparison.reductionImbalance)}</dd></div>
      </dl><p>Snapshot differences on identical contracts, not synchronized flow or identified writing. No directional inference.</p></>:<p role="status">Comparison unavailable: refresh for a newer snapshot with identical contracts and source scope.</p>}
    </div>}
    {mode!=='Dual'&&cards.map(card=><details className="pcr-radar-card" key={card.key}>
      <summary><div className="pcr-radar-top"><strong>{observation.underlying} <small>{money(observation.spot)}</small></strong><time>{time(observation.sourceTime)}</time></div>
        <div className="pcr-radar-main"><div><strong className={'pcr-radar-'+card.key.toLowerCase()}>{card.title}</strong><small>{expiry} · Observation</small></div><div><strong>{money(card.premium)}</strong><small>Reported LTP · not executable</small></div></div>
      </summary><dl><div><dt>Open interest</dt><dd>{fmt(card.oi)}</dd></div><div><dt>Reported IV</dt><dd>{fmt(card.iv)}</dd></div><div><dt>Observed bid / ask</dt><dd>{money(card.bid)} / {money(card.ask)}</dd></div><div><dt>Session volume</dt><dd>{fmt(card.volume)}</dd></div></dl><p>No entry reference, SL, target or P&amp;L: this is not a signal.</p>
    </details>)}
    {(mode==='All'||mode==='Dual')&&showDual&&near&&<details className="pcr-radar-card"><summary>
      <div className="pcr-radar-top"><strong>{observation.underlying} <small>{money(observation.spot)}</small></strong><time>{time(observation.sourceTime)}</time></div>
      <div className="pcr-radar-main"><div><strong>{near.strike} CE + PE</strong><small>{expiry} · Dual premium observation</small></div><div><strong>{near.call.premium!==null&&near.put.premium!==null?money(near.call.premium+near.put.premium):'Unavailable'}</strong><small>Sum of reported LTPs</small></div></div>
    </summary><dl><div><dt>CE LTP</dt><dd>{money(near.call.premium)}</dd></div><div><dt>PE LTP</dt><dd>{money(near.put.premium)}</dd></div></dl><p>This reported LTP sum is not a synchronized tradable basket value, entry, target or profit. Two-sided quotes, size and synchronization must qualify separately.</p></details>}
    {mode==='Dual'&&!showDual&&<p>Dual premium observation is limited to selected NIFTY or SENSEX expiry-day research.</p>}
    </>:<p>Verified current option observation unavailable. No synthetic data.</p>}
    </>}
  </section>;
}
