import {useEffect,useMemo,useState,useRef} from 'react';
import {api} from '../../utils/api';
import type {ResearchOptionChain} from '../../hooks/useKiteResearchOptionChain';
import {closestStrike,comparePcr,observePcr,volumePcr,type PcrObservation} from './pcrResearchModel';
import {adaptKitePcr} from './kitePcrAdapter';
import {PcrArchiveExport} from './PcrArchiveExport';
import {PcrDataCoverage} from './PcrDataCoverage';
import {quoteLot,quotePair} from './pcrQuoteEconomics';
import {appendObservation,emptyHistory,summarizeHistory} from './pcrPositioningHistory';
import {PcrPositioning} from './PcrPositioning';
import {PcrReplay,type ReplayScope} from './PcrReplay';
import {PcrSavedOpportunities} from './PcrSavedOpportunities';
import {PcrForegroundScan} from './PcrForegroundScan';
import {PcrAutomaticScan} from './PcrAutomaticScan';
import {PcrTransientScalp} from './PcrTransientScalp';
import {PcrOperationalReadiness} from './PcrOperationalReadiness';
import {PcrDurableRecorder} from './PcrDurableRecorder';
import {PcrDurableStream} from './PcrDurableStream';
import './pcrResearchRadar.css';

const modes=['All','Scalp','Intraday','BTST','Expiry','Dual'] as const;
type Mode=typeof modes[number];
const fmt=(n:number|null)=>n===null?'Unavailable':n.toLocaleString('en-IN',{maximumFractionDigits:2});
const money=(n:number|null)=>n===null?'Unavailable':'₹'+n.toFixed(2);
const time=(n:number)=>new Date(n).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',dateStyle:'short',timeStyle:'medium'});

export function PcrResearchRadar({chain,expiry,marketDate,now,archiveScope}:{chain?:ResearchOptionChain;expiry:string;marketDate:string;now:number;archiveScope?:ReplayScope}){
  const [mode,setMode]=useState<Mode>('All');
  const [streamSaved,setStreamSaved]=useState<{account:string;revision:number}|null>(null);
  const [tab,setTab]=useState<'signals'|'coverage'|'positioning'|'replay'>('signals');
  const [baseline,setBaseline]=useState<PcrObservation|null>(null);
  const snapshot=useMemo(()=>adaptKitePcr(chain,expiry),[chain,expiry]);
  const observation=useMemo(()=>observePcr(snapshot),[snapshot]);
  const replayScope=archiveScope&&snapshot&&snapshot.account===archiveScope.account&&snapshot.venue===archiveScope.venue?{...archiveScope,underlying:snapshot.underlying.toUpperCase()}:archiveScope;
  const [history,setHistory]=useState(emptyHistory);
  const [captureStatus,setCaptureStatus]=useState('');
  const [captureBusy,setCaptureBusy]=useState(false);
  const [recorderStatus,setRecorderStatus]=useState<{snapshot_count:number;receipt_count:number;account_payload_bytes:number;account_payload_limit:number;archive_capacity_available:boolean;next_allowed_ms:number|null}|null>(null);
  const captureLock=useRef(false);
  async function loadRecorderStatus(){
    if(!archiveScope||captureLock.current)return;
    captureLock.current=true;setCaptureBusy(true);setCaptureStatus('');setRecorderStatus(null);
    try{
      const x=await api.get<{account_id:string;automatic_recording:boolean;provider_capacity_verified:boolean;snapshot_count:number;receipt_count:number;account_payload_bytes:number;account_payload_limit:number;archive_capacity_available:boolean;next_allowed_ms:number|null}>('/api/v1/kite/research-workspace/pcr/recorder-status?'+new URLSearchParams({account_id:archiveScope.account}));
      if(x.account_id!==archiveScope.account||x.automatic_recording!==false||x.provider_capacity_verified!==false||![x.snapshot_count,x.receipt_count,x.account_payload_bytes,x.account_payload_limit].every(n=>Number.isSafeInteger(n)&&n>=0)||typeof x.archive_capacity_available!=='boolean'||!(x.next_allowed_ms===null||Number.isSafeInteger(x.next_allowed_ms)))throw new Error('Recorder status not verified');
      setRecorderStatus(x);
    }catch(e){setCaptureStatus(e instanceof Error?e.message:'Recorder status unavailable');}
    finally{captureLock.current=false;setCaptureBusy(false);}
  }
  async function saveObservation(){
    if(!snapshot||!observation||!archiveScope||snapshot.account!==archiveScope.account||snapshot.venue!==archiveScope.venue||captureLock.current)return;
    captureLock.current=true;setCaptureBusy(true);setCaptureStatus('');setRecorderStatus(null);
    try{
      const result=await api.post<{account_id:string;snapshot:{id:string;deduplicated:boolean;capture_receipt:{payload_available_ms:number;wire_receipt_known:false}|null}}>('/api/v1/kite/research-workspace/capture',{
        account_id:snapshot.account,underlying:snapshot.underlying.toUpperCase(),exchange:snapshot.venue,kind:'chain',recording:true
      });
      if(result.account_id!==snapshot.account||!result.snapshot||! /^[a-f0-9]{64}$/.test(result.snapshot.id))throw new Error('Archive receipt not verified');
      const r=result.snapshot.capture_receipt;
      if(typeof result.snapshot.deduplicated!=='boolean'||!(r===null||(r&&Number.isSafeInteger(r.payload_available_ms)&&r.payload_available_ms>0&&r.wire_receipt_known===false)))throw new Error('Recorder receipt not verified');
      setCaptureStatus((result.snapshot.deduplicated?'Existing identical observation retained: ':'Server-fetched observation saved: ')+result.snapshot.id.slice(0,12)+(r?' · Payload available '+time(r.payload_available_ms)+' IST':' · Original receipt unavailable'));
    }catch(e){setCaptureStatus(e instanceof Error?e.message:'Observation was not confirmed saved');}
    finally{captureLock.current=false;setCaptureBusy(false);}
  }
  useEffect(()=>{if(observation&&expiry>=marketDate)setHistory(h=>appendObservation(h,observation,now));},[observation,expiry,marketDate,now]);
  const historyCurrent=Boolean(observation&&expiry>=marketDate&&history.frames[history.frames.length-1]?.sourceTime===observation.sourceTime&&now-observation.sourceTime<=180_000);
  const comparison=baseline&&observation?comparePcr(baseline,observation):null;
  const near=observation?closestStrike(observation):null;
  const volumeRatio=volumePcr(observation);
  const rawNear=near?snapshot?.rows.find(row=>row?.strike===near.strike):undefined;
  const pair=near?quotePair(snapshot,near.strike,now):null;
  // Do not carry a prior observation onto an expired or unavailable chain.
  const eligible=observation&&expiry>=marketDate;
  const showDual=Boolean(eligible&&expiry===marketDate&&
    (observation.underlying.toUpperCase().replace(/^(NSE|BSE):/,'')==='NIFTY'||
     observation.underlying.toUpperCase().replace(/^(NSE|BSE):/,'')==='NIFTY 50'||
     observation.underlying.toUpperCase().replace(/^(NSE|BSE):/,'')==='SENSEX'));
  const cards=near&&eligible?[
    {key:'CE',title:near.strike+' CE',premium:near.call.premium,oi:near.call.oi,iv:near.call.iv,bid:near.call.bid,ask:near.call.ask,volume:near.call.volume,lot:quoteLot(rawNear?.call,now)},
    {key:'PE',title:near.strike+' PE',premium:near.put.premium,oi:near.put.oi,iv:near.put.iv,bid:near.put.bid,ask:near.put.ask,volume:near.put.volume,lot:quoteLot(rawNear?.put,now)},
  ]:[];
  return <section className="pcr-radar" aria-label="PCR opportunity radar">
    <header><div><h3>Opportunity radar</h3><p>Research only · selected underlying and expiry</p></div><span className="pcr-radar-count">0 qualified</span></header>
    <nav aria-label="PCR workspace views"><button type="button" aria-pressed={tab==='signals'} onClick={()=>setTab('signals')}>Signals</button><button type="button" aria-pressed={tab==='coverage'} onClick={()=>setTab('coverage')}>Data coverage</button><button type="button" aria-pressed={tab==='positioning'} onClick={()=>setTab('positioning')}>Positioning</button><button type="button" aria-pressed={tab==='replay'} onClick={()=>setTab('replay')}>Replay</button></nav>
    {tab==='coverage'?<><PcrDataCoverage snapshot={snapshot} baseline={baseline} now={now} timeline={historyCurrent?summarizeHistory(history):null}/>{archiveScope&&<><PcrArchiveExport key={'export:'+archiveScope.account} account={archiveScope.account}/><PcrOperationalReadiness key={archiveScope.account} account={archiveScope.account}/><PcrDurableRecorder key={'recorder:'+archiveScope.account} account={archiveScope.account}/></>}</>:tab==='positioning'?<PcrPositioning history={history} available={historyCurrent}/>:tab==='replay'?(replayScope?<PcrReplay key={JSON.stringify(replayScope)} scope={replayScope}/>:<p>Authorized research account unavailable.</p>):<>
    <nav aria-label="PCR signal horizons">{modes.map(item=><button key={item} type="button" aria-pressed={mode===item} onClick={()=>setMode(item)}>{item}</button>)}</nav>
    {eligible&&replayScope&&['All','Intraday','Expiry','Dual','BTST'].includes(mode)&&<PcrForegroundScan key={JSON.stringify([replayScope,expiry,mode])} scope={replayScope} expiry={expiry} initialMode={mode==='Expiry'?'directional':mode==='Dual'?'dual':mode==='BTST'?'btst':'continuation'}/>}
    {eligible&&replayScope&&replayScope.venue==='NFO'&&mode==='Scalp'&&snapshot&&<PcrTransientScalp key={JSON.stringify([replayScope,expiry])} scope={replayScope} expiry={expiry}
      symbols={[...new Set(snapshot.rows.flatMap(r=>[r?.call?.symbol,r?.put?.symbol]).filter((v):v is string=>typeof v==='string'&&/^[A-Z0-9&._-]{1,100}$/.test(v)))]}/>}
    {eligible&&replayScope&&mode==='All'&&<PcrAutomaticScan key={replayScope.account} account={replayScope.account}/>}
    {replayScope&&mode==='Scalp'&&<PcrDurableStream key={'stream:'+replayScope.account} account={replayScope.account} onSaved={()=>setStreamSaved(prev=>({account:replayScope.account,revision:(prev?.revision??0)+1}))}/>}
    {archiveScope&&<PcrSavedOpportunities key={archiveScope.account+':'+(streamSaved?.account===archiveScope.account?streamSaved.revision:0)} account={archiveScope.account} strategy={mode} autoLoad={streamSaved?.account===archiveScope.account}/>}
    <p role="status" className="pcr-radar-status">No validated {mode==='All'?'PCR':mode} signals. Entry, stop and target require executable quotes and independently validated evidence.</p>
    {eligible&&observation?<><div className="pcr-radar-capture">
      <div><strong>Positioning observations</strong><p>Oldest option quote: {time(observation.sourceTime)} IST</p></div>
      <button type="button" onClick={()=>setBaseline(observation)}>{baseline?'Replace comparison baseline':'Capture comparison baseline'}</button>
      {baseline&&<button type="button" onClick={()=>setBaseline(null)}>Clear</button>}
    </div>
    <p>Session volume PCR: {fmt(volumeRatio)} · returned contracts only</p>
    <button type="button" disabled={captureBusy||!snapshot||!observation||!archiveScope} onClick={()=>void saveObservation()}>{captureBusy?'Capturing…':'Save broker observation to research archive'}</button>
    {captureStatus&&<p role="status">{captureStatus}</p>}
    <button type="button" disabled={captureBusy||!archiveScope} onClick={()=>void loadRecorderStatus()}>Check recorder capacity</button>
    {recorderStatus&&<dl><div><dt>Saved observations</dt><dd>{recorderStatus.snapshot_count}</dd></div><div><dt>Receipts recorded</dt><dd>{recorderStatus.receipt_count}</dd></div><div><dt>Account payload usage</dt><dd>{(recorderStatus.account_payload_bytes/1048576).toFixed(2)} / {(recorderStatus.account_payload_limit/1048576).toFixed(2)} MiB</dd></div><div><dt>Archive capacity</dt><dd>{recorderStatus.archive_capacity_available?'Available':'Full — existing data preserved'}</dd></div><div><dt>Recorder next admission</dt><dd>{recorderStatus.next_allowed_ms?time(recorderStatus.next_allowed_ms)+' IST':'No prior lease'}</dd></div></dl>}
    <p>Save requests one bounded server-side REST capture, not the browser snapshot. A durable account cooldown applies; no background recording or provider capacity claim. Receipt is when the server reader returned the payload, not the exchange OI event or network arrival time. Existing data is retained at quota.</p>
    {baseline&&<div className="pcr-radar-comparison">
      <p>Baseline oldest quote: {time(baseline.sourceTime)} IST</p>
      {comparison?<><dl>
        <div><dt>CE net additions</dt><dd>{fmt(comparison.callAdds)}</dd></div>
        <div><dt>PE net additions</dt><dd>{fmt(comparison.putAdds)}</dd></div>
        <div><dt>CE net reductions</dt><dd>{fmt(comparison.callReductions)}</dd></div>
        <div><dt>PE net reductions</dt><dd>{fmt(comparison.putReductions)}</dd></div>
        <div><dt>Addition imbalance (PE − CE)</dt><dd>{fmt(comparison.addImbalance)}</dd></div>
        <div><dt>Reduction imbalance (CE − PE)</dt><dd>{fmt(comparison.reductionImbalance)}</dd></div>
      </dl><p>Snapshot differences on identical contracts, not synchronized flow or identified writing. No directional inference.</p></>:<p role="status">Comparison unavailable: refresh for a newer snapshot with identical contracts and source scope.</p>}
    </div>}
    {mode!=='Dual'&&cards.map(card=><details className="pcr-radar-card" key={card.key}>
      <summary><div className="pcr-radar-top"><strong>{observation.underlying} <small>{money(observation.spot)}</small></strong><time>{time(observation.sourceTime)}</time></div>
        <div className="pcr-radar-main"><div><strong className={'pcr-radar-'+card.key.toLowerCase()}>{card.title}</strong><small>{expiry} · Observation</small></div><div><strong>{money(card.premium)}</strong><small>Reported LTP · not executable</small></div></div>
      </summary><dl><div><dt>Open interest</dt><dd>{fmt(card.oi)}</dd></div><div><dt>Reported IV</dt><dd>{fmt(card.iv)}</dd></div><div><dt>Observed bid / ask</dt><dd>{money(card.bid)} / {money(card.ask)}</dd></div><div><dt>Session volume</dt><dd>{fmt(card.volume)}</dd></div></dl>{card.lot&&<p>Displayed one-lot buy / sell: {money(card.lot.entry)} / {money(card.lot.exit)} · {card.lot.quantity} units · book spread cost {money(card.lot.spreadCost)} before fees.</p>}<p>No entry reference, SL, target or P&amp;L: this is not a signal.</p>
    </details>)}
    {(mode==='All'||mode==='Dual')&&showDual&&near&&<details className="pcr-radar-card"><summary>
      <div className="pcr-radar-top"><strong>{observation.underlying} <small>{money(observation.spot)}</small></strong><time>{time(observation.sourceTime)}</time></div>
      <div className="pcr-radar-main"><div><strong>{near.strike} CE + PE</strong><small>{expiry} · Dual premium observation</small></div><div><strong>{near.call.premium!==null&&near.put.premium!==null?money(near.call.premium+near.put.premium):'Unavailable'}</strong><small>Sum of reported LTPs</small></div></div>
    </summary><dl><div><dt>CE LTP</dt><dd>{money(near.call.premium)}</dd></div><div><dt>PE LTP</dt><dd>{money(near.put.premium)}</dd></div></dl>{pair?<><dl><div><dt>Combined buy from displayed depth</dt><dd>{money(pair.entry)}</dd></div><div><dt>Combined sell from displayed depth</dt><dd>{money(pair.exit)}</dd></div><div><dt>One-lot debit · {pair.quantity} units per leg</dt><dd>{money(pair.debit)}</dd></div><div><dt>Immediate spread cost</dt><dd>{money(pair.spreadCost)}</dd></div></dl><p>Quote-only estimate before charges; fills and simultaneous execution are not guaranteed.</p></>:<p>Combined book valuation unavailable: fresh synchronized two-sided depth and equal lot quantities required.</p>}</details>}
    {mode==='Dual'&&!showDual&&<p>Dual premium observation is limited to selected NIFTY or SENSEX expiry-day research.</p>}
    </>:<p>Verified current option observation unavailable. No synthetic data.</p>}
    </>}
  </section>;
}
