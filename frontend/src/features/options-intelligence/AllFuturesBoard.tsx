import {useEffect,useRef,useState,type CSSProperties} from 'react';
import {api} from '../../utils/api';
import {Glyph} from '../../art/glyphs/Glyph';
import type {FutureUnderlying} from './model';
import {marketBreadth,observedExchangeBreadth,parseMarketQuote,retryableFutureKeys,type MarketQuote} from './marketSnapshot';

const BATCH=25;
const fmt=(n:number)=>new Intl.NumberFormat('en-IN',{maximumFractionDigits:2}).format(n);

/**
 * Original Sterling read-only breadth board. Progressive batches avoid
 * excessive broker requests and make incomplete observation explicit.
 */
export function AllFuturesBoard({accountId,universe,complete,onInspect}:{
  accountId:string;
  universe:readonly FutureUnderlying[];
  complete:boolean;
  onInspect:(underlying:string)=>void;
}){
  const [quotes,setQuotes]=useState<Record<string,MarketQuote>>({});
  const [attempted,setAttempted]=useState<string[]>([]);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [clock,setClock]=useState(()=>Date.now());
  const [viewMode,setViewMode]=useState<'cards'|'heatmap'>('cards');
  const [pinnedOnly,setPinnedOnly]=useState(false);
  const [pinned,setPinned]=useState<string[]>([]);
  const generation=useRef(0);
  useEffect(()=>{
    const timer=setInterval(()=>setClock(Date.now()),30_000);
    return ()=>{clearInterval(timer);generation.current++;};
  },[]);
  const scopedUniverse=pinnedOnly
    ? universe.filter(row=>pinned.includes(row.exchange+':'+row.contract))
    : universe;
  const keys=scopedUniverse.map(row=>row.exchange+':'+row.contract);
  const keysSet=new Set(keys);
  const seen=new Set(attempted);
  const pending=scopedUniverse.filter(row=>!seen.has(row.exchange+':'+row.contract));
  const remaining=pending.length;
  const retryable=retryableFutureKeys(scopedUniverse,attempted,quotes,clock);
  // Derive on each scope/pin change. A memo keyed only by quotes/universe
  // would leak non-pinned rows into the pinned-only visualization.
  const observation=Object.values(quotes).filter(row=>keysSet.has(row.key));
  const stats=marketBreadth(observation,clock);
  const exchangeSplit=observedExchangeBreadth(observation,clock);
  const ordered=observation.filter(row=>clock-row.asOf<=5*60_000&&row.asOf<=clock+30_000)
    .sort((a,b)=>b.movePct-a.movePct||a.key.localeCompare(b.key));
  const attemptedCount=keys.filter(key=>seen.has(key)).length;
  const allObserved=complete && !pinnedOnly && scopedUniverse.length>0 && attemptedCount===scopedUniverse.length &&
    stats.observed===scopedUniverse.length;
  const capture=async()=>{
    if(busy||pending.length===0)return;
    const batch=pending.slice(0,BATCH);
    const generationAtStart=++generation.current;
    setBusy(true);setError('');
    try{
      const q=new URLSearchParams(batch.map(row=>['i',row.exchange+':'+row.contract] as [string,string]));
      const reply=await api.get<{account_id:string;quotes:Record<string,unknown>}>('/api/v1/kite/research-quotes?'+q.toString()+'&account_id='+encodeURIComponent(accountId));
      if(reply.account_id!==accountId)throw new Error('Research account identity was not confirmed.');
      const raw=reply.quotes;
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
  const togglePin=(key:string)=>{
    setPinned(previous=>previous.includes(key)?previous.filter(x=>x!==key):[...previous,key]);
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
        <div className="options-lab-market-layout" role="group" aria-label="Futures board visualization">
          <button type="button" className="options-lab-secondary"
            aria-pressed={viewMode==='cards'} onClick={()=>setViewMode('cards')}>Cards</button>
          <button type="button" className="options-lab-secondary"
            aria-pressed={viewMode==='heatmap'} onClick={()=>setViewMode('heatmap')}>Heatmap</button>
        </div>
        <label className="options-lab-pinned-filter">
          <input type="checkbox" checked={pinnedOnly}
            onChange={event=>setPinnedOnly(event.target.checked)}/>
          Pinned only ({pinned.length})
        </label>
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
      {allObserved?'Every underlying in the current full-list scope has a fresh verified quote (snapshot only).':
        'Current scope is partial or filtered — no full-market ranking is claimed.'}
      {' '}Attempted {attemptedCount}/{scopedUniverse.length} scoped futures; {stats.observed} fresh and usable.
      {' '}Scope follows the All F&amp;O search and exchange filters; pinned-only shows locally selected cards. Rate limit: one operator-triggered batch of at most {BATCH}; no background polling.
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
      <div className="options-lab-market-exchanges" role="group" aria-label="Observed exchange-by-exchange futures breadth">
        {exchangeSplit.map(({exchange,breadth})=><section key={exchange}
          className="options-lab-market-exchange" aria-label={exchange+' sampled futures breadth'}>
          <header><strong>{exchange}</strong><span>Observed {breadth.observed}</span>
            <span>Median {breadth.medianPct==null?'—':(breadth.medianPct>=0?'+':'')+breadth.medianPct.toFixed(2)+'%'}</span></header>
          <div className="options-lab-market-exchange-meter" aria-hidden="true">
            <i data-direction="up" style={{width:100*breadth.up/breadth.observed+'%'}}/>
            <i data-direction="flat" style={{width:100*breadth.flat/breadth.observed+'%'}}/>
            <i data-direction="down" style={{width:100*breadth.down/breadth.observed+'%'}}/>
          </div>
          <small>Advancing {breadth.up} · unchanged {breadth.flat} · declining {breadth.down}</small>
        </section>)}
      </div>
      <div className="options-lab-market-grid" data-mode={viewMode} role="list" aria-label="Observed futures movers">
        {ordered.map(row=><div role="listitem" key={row.key}
          className="options-lab-market-cell"
          data-direction={row.movePct>0?'up':row.movePct<0?'down':'flat'}
          style={{'--market-intensity':Math.min(44,Math.round(Math.abs(row.movePct)*7+8))+'%'} as CSSProperties}>
          <button type="button"
            className="options-lab-market-tile" data-direction={row.movePct>0?'up':row.movePct<0?'down':'flat'}
            onClick={()=>onInspect(row.underlying)} aria-label={'Inspect '+row.underlying+' futures and OI'} title={'Inspect '+row.underlying+' research chain'}>
          <span className="options-lab-market-title"><strong>{row.underlying}</strong><small>{row.exchange}</small></span>
          <span className="options-lab-market-delta">{row.movePct>=0?'+':''}{row.movePct.toFixed(2)}%</span>
          <span className="options-lab-market-meter" aria-hidden="true"><i style={{width:Math.min(100,Math.abs(row.movePct)*20)+'%'}}/></span>
          <span className="options-lab-market-foot">₹{fmt(row.price)} · OI {fmt(row.oi)}</span>
          <small className="options-lab-market-time">Broker {new Date(row.asOf).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata'})} IST</small>
          </button>
          <button type="button" className="options-lab-market-pin" aria-pressed={pinned.includes(row.key)}
            aria-label={(pinned.includes(row.key)?'Unpin ':'Pin ')+row.underlying+' '+row.exchange}
            onClick={()=>togglePin(row.key)}>{pinned.includes(row.key)?'Unpin':'Pin'}</button>
        </div>)}
      </div>
      <p className="options-lab-note">Best observed: {stats.leader?.underlying} · worst observed: {stats.laggard?.underlying}. Values compare last traded futures price with the quote's previous close; they do not measure buyers, sellers or capital inflow. Prices and OI are shown only for fresh provider-timestamped quotes.</p>
    </>}
    {!stats.observed&&<div className="options-lab-empty">{pinnedOnly&&pinned.length===0
      ?'No underlyings pinned. Switch off Pinned only, scan futures, then pin a verified observed name.'
      :scopedUniverse.length===0
      ?'The current filters contain no futures. Broaden the exchange or search scope.'
      :'No valid current futures quotes in the current scope. Choose Scan next during market hours; no demo prices are substituted.'}</div>}
    <p className="options-lab-note">Cards and heatmap show exactly the same verified futures price changes versus the previous close. Color and area are visual encodings, not a sector index, institutional flow metric or execution signal. Pins are temporary to this broker research view.</p>
  </section>;
}
