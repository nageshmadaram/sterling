import {useEffect,useMemo,useRef,useState} from 'react';
import {api} from '../../utils/api';
import {Glyph} from '../../art/glyphs/Glyph';
import type {FutureUnderlying} from './model';
import {marketBreadth,parseMarketQuote,retryableFutureKeys,type MarketQuote} from './marketSnapshot';

const BATCH=25;
const fmt=(n:number)=>new Intl.NumberFormat('en-IN',{maximumFractionDigits:2}).format(n);

/**
 * Original Sterling read-only breadth board. Progressive batches avoid
 * excessive broker requests and make incomplete observation explicit.
 */
export function AllFuturesBoard({universe,complete,onInspect}:{
  universe:readonly FutureUnderlying[];
  complete:boolean;
  onInspect:(underlying:string)=>void;
}){
  const [quotes,setQuotes]=useState<Record<string,MarketQuote>>({});
  const [attempted,setAttempted]=useState<string[]>([]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [clock,setClock]=useState(()=>Date.now());
  const generation=useRef(0);
  useEffect(()=>{
    const timer=setInterval(()=>setClock(Date.now()),30_000);
    return ()=>{clearInterval(timer);generation.current++;};
  },[]);
  const keys=universe.map(row=>row.exchange+':'+row.contract);
  const seen=new Set(attempted);
  const pending=universe.filter(row=>!seen.has(row.exchange+':'+row.contract));
  const remaining=pending.length;
  const retryable=retryableFutureKeys(universe,attempted,quotes,clock);
  const observation=useMemo(
    ()=>Object.values(quotes).filter(row=>keys.includes(row.key)),
    // Keys depend on the broker instrument list; the parent remounts on master refresh.
    [quotes,universe],
  );
  const stats=marketBreadth(observation,clock);
  const ordered=observation.filter(row=>clock-row.asOf<=5*60_000&&row.asOf<=clock+30_000)
    .sort((a,b)=>b.movePct-a.movePct||a.key.localeCompare(b.key));
  const attemptedCount=attempted.length;
  const allObserved=complete && universe.length>0 && attemptedCount===universe.length &&
    stats.observed===universe.length;
  const capture=async()=>{
    if(busy||pending.length===0)return;
    const batch=pending.slice(0,BATCH);
    const generationAtStart=++generation.current;
    setBusy(true);setError('');
    try{
      const q=new URLSearchParams(batch.map(row=>['i',row.exchange+':'+row.contract] as [string,string]));
      const raw=await api.get<Record<string,unknown>>('/api/v1/kite/quote?'+q.toString());
      if(generation.current!==generationAtStart)return;
      const now=Date.now();
      const updates:Record<string,MarketQuote>={};
      for(const row of batch){
        const key=row.exchange+':'+row.contract;
        const valid=parseMarketQuote(row,raw?.[key],now);
        if(valid)updates[key]=valid;
      }
      setQuotes(prev=>({...prev,...updates}));
      setAttempted(prev=>[...prev,...batch.map(row=>row.exchange+':'+row.contract)]);
      setClock(now);
      if(Object.keys(updates).length!==batch.length){
        setError('Some quotes were missing, lacked a valid previous close/OI, or had stale provider timestamps. They are excluded from breadth calculations.');
      }
    }catch(cause){
      if(generation.current===generationAtStart)
        setError(cause instanceof Error?cause.message:'Quote batch failed; no market values were substituted.');
    }finally{
      if(generation.current===generationAtStart)setBusy(false);
    }
  };
  const retryUnavailable=()=>{
    if(busy||!retryable.length)return;
    generation.current++;
    const bad=new Set(retryable);
    setAttempted(previous=>previous.filter(key=>!bad.has(key)));
    setQuotes(previous=>Object.fromEntries(Object.entries(previous).filter(([key])=>!bad.has(key))));
    setError('Unavailable or expired quotes are queued for another manual scan; other observed quotes are preserved.');
  };
  const clear=()=>{
    generation.current++;
    setQuotes({});setAttempted([]);setError('');setBusy(false);setClock(Date.now());
  };
  return <section className="options-lab-market-board" aria-label="Verified futures market breadth">
    <header className="options-lab-market-head">
      <div><h3>All F&amp;O · futures breadth</h3>
        <p>Compare current broker quotes across observed futures; ranks and medians describe only validated quotes. This is not a continuous flow tape, sector index or trading signal.</p>
      </div>
      <div className="options-lab-market-actions">
        <button type="button" className="options-lab-primary" disabled={busy||!remaining}
          onClick={()=>void capture()}>
          <Glyph name="refresh" size={15}/>{busy?'Reading KITE quotes…':remaining?'Scan next '+Math.min(remaining,BATCH):'All batches attempted'}
        </button>
        <button type="button" className="options-lab-secondary" disabled={busy||!retryable.length}
          onClick={retryUnavailable}>Retry unavailable ({retryable.length})</button>
        <button type="button" className="options-lab-secondary" disabled={busy||!attemptedCount}
          onClick={clear}>Clear samples</button>
      </div>
    </header>
    <p className="options-lab-provenance" role="status">
      {allObserved?'All currently listed futures have a fresh verified quote (snapshot only).':
        'Partial observation — no full-market ranking is claimed.'}
      {' '}Attempted {attemptedCount}/{universe.length} futures; {stats.observed} fresh and usable.
      {' '}Rate limit: one operator-triggered batch of at most {BATCH}; no background polling.
    </p>
    {error&&<p role="alert" className="options-lab-note">{error}</p>}
    {stats.observed>0&&<>
      <div className="options-lab-market-stats" aria-label="Observed market breadth">
        <div><small>Observed</small><strong>{stats.observed}</strong></div>
        <div><small>Advancing</small><strong>{stats.up}</strong></div>
        <div><small>Declining</small><strong>{stats.down}</strong></div>
        <div><small>Unchanged</small><strong>{stats.flat}</strong></div>
        <div><small>Median change · observed</small>
          <strong>{stats.medianPct==null?'—':(stats.medianPct>=0?'+':'')+stats.medianPct.toFixed(2)+'%'}</strong></div>
      </div>
      <div className="options-lab-market-grid" role="list" aria-label="Observed futures movers">
        {ordered.map(row=><div role="listitem" key={row.key}><button type="button"
          className="options-lab-market-tile" data-direction={row.movePct>0?'up':row.movePct<0?'down':'flat'}
          onClick={()=>onInspect(row.underlying)} title={'Inspect '+row.underlying+' option chain'}>
          <span className="options-lab-market-title"><strong>{row.underlying}</strong><small>{row.exchange}</small></span>
          <span className="options-lab-market-delta">{row.movePct>=0?'+':''}{row.movePct.toFixed(2)}%</span>
          <span className="options-lab-market-meter" aria-hidden="true"><i style={{width:Math.min(100,Math.abs(row.movePct)*20)+'%'}}/></span>
          <span className="options-lab-market-foot">₹{fmt(row.price)} · OI {fmt(row.oi)}</span>
          <small className="options-lab-market-time">Broker {new Date(row.asOf).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata'})} IST</small>
        </button></div>)}
      </div>
      <p className="options-lab-note">Best observed: {stats.leader?.underlying} · worst observed: {stats.laggard?.underlying}. Values compare last traded futures price with the quote's previous close; they do not measure buyers, sellers or capital inflow. Prices and OI are shown only for fresh provider-timestamped quotes.</p>
    </>}
    {!stats.observed&&<div className="options-lab-empty">No valid current futures quotes in the sampled batches. Choose “Scan next” during market hours to gather an authenticated snapshot; no demo prices are substituted.</div>}
  </section>;
}
