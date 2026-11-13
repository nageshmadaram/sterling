import {useEffect,useMemo,useRef,useState} from 'react';
import {api} from '../../utils/api';
import {Glyph} from '../../art/glyphs/Glyph';
import {FlowQuadrantChart} from './FlowQuadrantChart';
import {compareFutureQuotes,isFreshFutureQuote,isVisibleFlowComparison,parseFutureQuote,type FlowComparison,type FuturesObservation} from './futuresFlow';
import type {FutureUnderlying} from './model';
const fmt=(value:number)=>new Intl.NumberFormat('en-IN',{maximumFractionDigits:2}).format(value);
const BATCH_SIZE=25;
type Snapshot={at:number; quotes:Record<string,FuturesObservation>};
export function FuturesFlowPane({accountId,universe,loaded,complete,onLoad}:{
  accountId:string;
  universe:FutureUnderlying[];loaded:boolean;complete:boolean;onLoad:()=>void
}){
  const [filter,setFilter]=useState('');
  const [batch,setBatch]=useState(0);
  const [fetching,setFetching]=useState(false);
  const [error,setError]=useState('');
  const [clock,setClock]=useState(()=>Date.now());
  const [focusedKey,setFocusedKey]=useState<string|null>(null);
  const [last,setLast]=useState<Snapshot|null>(null);
  const lastRef=useRef<Snapshot|null>(null);
  const requestGeneration=useRef(0);
  useEffect(()=>{
    const timer=setInterval(()=>setClock(Date.now()),30_000);
    return ()=>{clearInterval(timer);requestGeneration.current++;};
  },[]);
  const [comparisons,setComparisons]=useState<Record<string,FlowComparison>>({});
  const matched=useMemo(()=>universe.filter(row=>row.underlying.includes(filter.trim().toUpperCase())),[filter,universe]);
  const start=batch*BATCH_SIZE;
  const selected=matched.slice(start,start+BATCH_SIZE);
  const symbols=selected.map(row=>row.exchange+':'+row.contract);
  const points=selected.flatMap(row=>{
    const key=row.exchange+':'+row.contract,comparison=comparisons[key];
    // A previously verified comparison stops being current when the latest
    // broker quote expires; do not leave stale positioning labels visible.
    const latest=last?.quotes[key];
    return comparison&&isVisibleFlowComparison(comparison,latest,clock)
      ?[{key,name:row.underlying,exchange:row.exchange,...comparison}]:[];
  });
  const maxAbs=Math.max(0.01,...points.map(row=>Math.abs(row.pricePct)));
  const sample=async()=>{
    if(fetching||symbols.length===0)return;
    // Every request gets a generation so an older response cannot replace a newer capture.
    const generation=++requestGeneration.current;
    setFetching(true);setError('');
    try {
      const url='/api/v1/kite/research-quotes?account_id='+encodeURIComponent(accountId)+'&'+new URLSearchParams(symbols.map((value):[string,string]=>['i',value])).toString();
      const reply=await api.get<{account_id:string;quotes:Record<string,unknown>}>(url);
      if(reply.account_id!==accountId)throw new Error('Research account identity was not confirmed.');
      const raw=reply.quotes;
      if(generation!==requestGeneration.current)return;
      const next:Snapshot={at:Date.now(),quotes:{}};
      let staleCount=0;
      for(const key of symbols){
        const quote=parseFutureQuote(key,raw?.[key]);
        if(quote && isFreshFutureQuote(quote,next.at))next.quotes[key]=quote;
        else staleCount++;
      }
      if(!Object.keys(next.quotes).length){
        setError('No current broker-timestamped futures quotes were available ('+staleCount+' invalid/stale). The prior sample is preserved.');
        return;
      }
      const earlier=lastRef.current;
      const compared:Record<string,FlowComparison>={};
      if(earlier)for(const key of symbols){
        const outcome=compareFutureQuotes(earlier.quotes[key],next.quotes[key]);
        if(outcome)compared[key]=outcome;
      }
      lastRef.current=next;
      setClock(next.at);
      setLast(next);
      setComparisons(compared);
    }catch(cause){if(generation===requestGeneration.current)setError(cause instanceof Error?cause.message:'Futures quote request failed.');}
    finally{if(generation===requestGeneration.current)setFetching(false);}
  };
  const reset=()=>{requestGeneration.current++;setComparisons({});lastRef.current=null;setLast(null);setError('');setFocusedKey(null);setFetching(false);};
  const selectFilter=(value:string)=>{setFilter(value);setBatch(0);reset();};
  const changeBatch=(value:number)=>{setBatch(value);reset();};
  return <div className="options-lab-workspace">
    <div className="options-lab-overview">
      <div><h3>Futures positioning monitor</h3><p>Two broker-timestamped observations establish price and open-interest changes. Not exchange order-book or participant-level order flow.</p></div>
      {!loaded?<button type="button" className="options-lab-primary" onClick={onLoad}>Load universe</button>
      :<button type="button" className="options-lab-primary" disabled={fetching||!symbols.length} onClick={()=>void sample()}>
        <Glyph name="refresh" size={15}/>{fetching?'Capturing…':last?'Capture next snapshot':'Capture baseline'}</button>}
    </div>
    <p className="options-lab-provenance" role="status">
      {complete?'Universe snapshot coverage verified.':'Universe incomplete or not verified.'} Samples at most {BATCH_SIZE} contracts per request; missing/stale OI or quote timestamps are never imputed.
      {last&&' Last sample request '+new Date(last.at).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})+' IST.'}
    </p>
    {error&&<p role="alert">{error}</p>}
    {loaded&&<div className="options-lab-filters">
      <label>Filter underlyings<input type="search" value={filter} placeholder="Index or stock" onChange={event=>selectFilter(event.target.value)}/></label>
      <label>Universe batch<select value={batch} onChange={event=>changeBatch(Number(event.target.value))}>
        {Array.from({length:Math.ceil(matched.length/BATCH_SIZE)},(_,index)=><option value={index} key={index}>Contracts {index*BATCH_SIZE+1}–{Math.min(matched.length,(index+1)*BATCH_SIZE)}</option>)}
      </select></label>
    </div>}
    {last&&!points.length&&<div className="options-lab-empty">No current comparable positioning sample is available. A previously valid comparison may have expired; capture a fresh pair of broker-timestamped quotes. Unchanged or missing timestamps produce no directional classification.</div>}
    {points.length>0&&<>
      <div className="options-lab-count">Verified consecutive quote observations: {points.length} / {selected.length} sampled contracts. Comparisons only use the same expiry contract.</div>
      <FlowQuadrantChart rows={points} selected={focusedKey} onSelect={setFocusedKey}/>
      <div className="options-lab-flow" role="table" aria-label="Broker-timestamped futures positioning">
        <div className="options-lab-flow-head" role="row"><span>Underlying</span><span>Price move</span><span>OI change</span><span>Positioning</span></div>
        {points.slice().sort((a,b)=>Math.abs(b.pricePct)-Math.abs(a.pricePct)).map(row=><div className="options-lab-flow-row" data-selected={focusedKey===row.key} role="row" key={row.key}>
          <strong>{row.name}<small> {row.exchange} · {new Date(row.endedAt).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit'})} IST</small></strong>
          <div><div className="options-lab-flow-bar" data-positive={row.pricePct>=0}><i style={{width:Math.max(2,100*Math.abs(row.pricePct)/maxAbs)+'%'}}/></div><span>{row.pricePct>=0?'+':''}{row.pricePct.toFixed(2)}%</span></div>
          <span>{row.oiChange>=0?'+':''}{fmt(row.oiChange)}{row.oiPct==null?'':' ('+row.oiPct.toFixed(1)+'%)'}</span>
          <span>{row.state}</span>
        </div>)}
      </div>
    </>}
    <p className="options-lab-note">Classification: price ↑ + OI ↑ = long build-up; price ↓ + OI ↑ = short build-up; price ↑ + OI ↓ = short covering; price ↓ + OI ↓ = long unwinding. These are descriptive heuristics, not proof of trader intent. Time-series history, option-writer positioning, actual traded order flow and market-wide rankings are not included.</p>
  </div>;
}
