import {useEffect,useMemo,useRef,useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {api} from '../../utils/api';
import {useKiteExchanges} from '../../hooks/useKiteExchanges';
import {numberLabel as n,timeLabel as t,validWorkspace,type Workspace,type Snapshot} from './types';
import './researchWorkspace.css';
import {ChainStudies} from './ChainStudies';
import {deferredOiShare} from './chainAnalytics';
import {SavedScreener} from './SavedScreener';
import {ParticipantPositioning} from './ParticipantPositioning';
import {ContractHistory} from '../brokers/ContractHistory';
import {HistoricalStudies} from './HistoricalStudies';

const DEFAULT_BASE='/api/v1/kite/research-workspace';
type WorkspaceProps={ownerId?:string;accountId:string;apiBase?:string;providerId?:string;canAcquire?:boolean;capabilities?:{chain:boolean;curve:boolean;history:boolean}};
const today=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
export function ResearchWorkspace(props:WorkspaceProps){return <AccountWorkspace key={(props.apiBase??DEFAULT_BASE)+':'+props.accountId} {...props}/>;}
function AccountWorkspace({ownerId,accountId,apiBase:base=DEFAULT_BASE,providerId,canAcquire=true,capabilities={chain:true,curve:true,history:true}}:WorkspaceProps){
  const validScope=(value:unknown,account:string,name:string,cursor=''):value is Workspace=>validWorkspace(value,account,name,cursor,providerId);
  const [underlying,setUnderlying]=useState('NIFTY');
  const [entry,setEntry]=useState('NIFTY');
  const [exchange,setExchange]=useState<'NFO'|'BFO'>('NFO');
  const [loaded,setLoaded]=useState(false);
  const [cursor,setCursor]=useState('');
  const [selected,setSelected]=useState('');
  const [inspected,setInspected]=useState<Snapshot|null>(null);
  const [expiry,setExpiry]=useState('');
  const [captureExpiry,setCaptureExpiry]=useState('');
  const [playing,setPlaying]=useState(false);
  const [candleIndex,setCandleIndex]=useState(0);
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState('');
  const [error,setError]=useState('');
  const generation=useRef(0);
  const enabled=useKiteExchanges();
  const venueEnabled=enabled.includes(exchange);
  useEffect(()=>{generation.current++;setBusy(false);setPlaying(false);setMessage('');setError('');setCursor('');return()=>{generation.current++;};},[accountId,underlying,exchange,venueEnabled]);
  const query=useQuery({queryKey:['research-workspace',base,accountId,underlying,cursor],enabled:loaded,
    queryFn:async()=>{
      const result=await api.get<Workspace>(base+'?'+new URLSearchParams({account_id:accountId,underlying,cursor}));
      if(!validScope(result,accountId,underlying,cursor))throw new Error('Stored research identity was not confirmed.');
      return result;
    },retry:false,staleTime:0,refetchOnWindowFocus:false});
  const data=!query.isError&&validScope(query.data,accountId,underlying,cursor)?query.data:undefined;
  const snapshots=useMemo(()=>{const rows=data?.snapshots.filter(row=>row.exchange===exchange)??[];if(inspected&&inspected.underlying===underlying&&inspected.exchange===exchange&&!rows.some(r=>r.id===inspected.id))rows.push(inspected);return rows.sort((a,b)=>a.asof_ms-b.asof_ms||a.id.localeCompare(b.id));},[data,exchange,underlying,inspected]);
  const snapshot=selected?snapshots.find(row=>row.id===selected):snapshots.at(-1);
  const historicalSnapshots=useMemo(()=>snapshots.filter((s):s is Extract<Snapshot,{kind:'historical_oi'}>=>s.kind==='historical_oi'),[snapshots]);
  const position=snapshot?snapshots.indexOf(snapshot):0;
  useEffect(()=>{
    if(!playing)return;
    const timer=setInterval(()=>{
      const i=snapshots.findIndex(s=>s.id===selected);
      if(i>=snapshots.length-1){setPlaying(false);return;}
      setSelected(snapshots[Math.max(0,i+1)].id);
    },1000);return()=>clearInterval(timer);
  },[playing,snapshots,selected]);
  useEffect(()=>{setCandleIndex(0);},[snapshot?.id]);
  const action=async(fn:()=>Promise<unknown>,success:string)=>{
    if(busy)return;
    const current=++generation.current;setBusy(true);setError('');setMessage('');
    try{
      const response=await fn() as {account_id?:string;snapshot?:Snapshot};
      if(current!==generation.current)return;
      if(response.account_id!==accountId)throw new Error('Response account identity was not confirmed.');
      if(response.snapshot){if(!validScope({account_id:accountId,underlying,snapshots:[response.snapshot],snapshot_count:1,returned_limit:200},accountId,underlying))throw new Error('Captured observation scope or shape was not confirmed.');setInspected(response.snapshot);setSelected(response.snapshot.id);}
      setLoaded(true);if(cursor)setCursor('');else await query.refetch();
      if(current===generation.current){setMessage(success);return true;}
    }catch(cause){if(current===generation.current)setError(cause instanceof Error?cause.message:'Research save failed.');}
    finally{if(current===generation.current)setBusy(false);}
  };
  const inspect=async(symbol:string,venue:'NFO'|'BFO',identity:string)=>{
    if(busy)return;const current=++generation.current;setBusy(true);setError('');setPlaying(false);
    try{const result=await api.get<{account_id:string;snapshot:Snapshot}>(base+'/observation/'+encodeURIComponent(identity)+'?'+new URLSearchParams({account_id:accountId}));
      if(current!==generation.current)return;
      if(result.account_id!==accountId||result.snapshot?.id!==identity||result.snapshot?.exchange!==venue||!validScope({account_id:accountId,underlying:symbol,snapshots:[result.snapshot],snapshot_count:1,returned_limit:200},accountId,symbol))throw new Error('Selected observation identity was not confirmed.');
      setEntry(symbol);setUnderlying(symbol);setExchange(venue);setInspected(result.snapshot);setSelected(identity);setLoaded(true);setCursor('');if(symbol===underlying&&venue===exchange&&!cursor)void query.refetch();
    }catch(error){if(current===generation.current)setError(error instanceof Error?error.message:'Selected observation could not be read.');}
    finally{if(current===generation.current)setBusy(false);}
  };
  const capture=(kind:'chain'|'curve')=>action(()=>api.post(base+'/capture',{account_id:accountId,underlying,exchange,kind,...(providerId&&captureExpiry&&kind==='chain'?{expiry:captureExpiry}:{})}),'Verified observation saved.');
  const [optionContract,setOptionContract]=useState<{side:'call'|'put';strike:number}|null>(null);
  const [historyContract,setHistoryContract]=useState('');const [from,setFrom]=useState('');const [to,setTo]=useState('');const [interval,setIntervalChoice]=useState('day');
  const curve=[...snapshots].reverse().find(s=>s.kind==='curve');
  const activeContracts=curve?.kind==='curve'?curve.contracts:[];
  useEffect(()=>{setHistoryContract('');setOptionContract(null);},[underlying,exchange]);
  const selectedExpiry=snapshot?.kind==='chain'?(snapshot.expiries.find(row=>row.expiry===expiry)??snapshot.expiries[0]):undefined;
  const candle=snapshot?.kind==='historical_oi'?snapshot.candles[Math.min(candleIndex,snapshot.candles.length-1)]:undefined;
  return <section className="research-workspace" aria-label="Chain and positioning history">
    <header><h3>Chain & OI / Positioning history</h3><p>Account-scoped market observations. Replay is historical, never a live signal. No orders or external notifications.</p></header>
    <form className="research-controls" onSubmit={event=>{event.preventDefault();if(!/^[A-Z0-9 .&_/-]{1,50}$/.test(entry.trim())){setError('Enter a valid uppercase underlying.');return;}setUnderlying(entry.trim());setLoaded(true);setSelected('');setPlaying(false);}}>
      <label>Research underlying<input value={entry} maxLength={50} onChange={e=>setEntry(e.target.value.toUpperCase())}/></label>
      <label>Research venue<select value={exchange} onChange={e=>{setExchange(e.target.value as 'NFO'|'BFO');setSelected('');}}><option>NFO</option><option>BFO</option></select></label>
      {providerId&&capabilities.chain&&<label className="research-expiry-control">Capture expiry (optional)<input type="date" value={captureExpiry} onChange={e=>setCaptureExpiry(e.target.value)}/></label>}
      <button type="submit" disabled={busy}>Load saved research</button>
    </form>
    {!venueEnabled&&<p role="status">This venue is disabled in Exchange Filters. Stored history remains readable; new provider requests are disabled.</p>}
    <div className="research-actions"><button disabled={busy||!venueEnabled||!canAcquire||!capabilities.chain} onClick={()=>void capture('chain')}>Capture OI / IV observation</button><button disabled={busy||!venueEnabled||!canAcquire||!capabilities.curve} onClick={()=>void capture('curve')}>Capture futures curve</button></div>
    {busy&&<p role="status">Saving research…</p>}{query.isFetching&&<p role="status">Loading saved research…</p>}
    {(error||query.isError)&&<p role="alert">{error||'Research storage could not be read. Reload to retry; retained results are hidden.'}</p>}
    {message&&<p role="status">{message}</p>}
    <p>History contains actual captures and returned provider candles only. Missing intervals are not interpolated. Historical IV comes only from captured, valid reported IV; the historical candle endpoint does not supply IV.</p>
    {!data&&<p>No stored research loaded.</p>}
    {data&&<>
      {inspected&&!data.snapshots.some(r=>r.id===inspected.id)&&<p>The selected recorded observation is shown alongside this page; other missing observations are not filled.</p>}
      <p>{data.snapshot_count} stored observations for {underlying}; up to {data.returned_limit} returned on this page. {snapshots.length} in selected venue.</p>
      <div className="research-actions"><button disabled={busy||query.isFetching} onClick={()=>void query.refetch()}>Reload saved research</button><a download={'sterling-research-'+underlying+'.json'} href={'data:application/json;charset=utf-8,'+encodeURIComponent(JSON.stringify(data,null,2))}>Export loaded research JSON</a></div>
      <div className="research-actions"><button disabled={!cursor||busy} onClick={()=>{setCursor('');setSelected('');setPlaying(false);}}>Newest observations</button><button disabled={!data.next_cursor||busy} onClick={()=>{setCursor(data.next_cursor!);setSelected('');setPlaying(false);}}>Older observations</button></div>
      <section aria-label="Historical replay"><h4>Historical replay</h4>
        {!snapshot?<p>No observations in this scope. Capture verified data or fetch supported historical OI; no sample history is generated.</p>:<>
          <label>Observation<select value={snapshot.id} onChange={e=>{setSelected(e.target.value);setPlaying(false);}}>{snapshots.map(s=><option key={s.id} value={s.id}>{t(s.asof_ms)} · {s.kind}</option>)}</select></label>
          <div className="research-actions"><button disabled={position<=0} onClick={()=>{setPlaying(false);setSelected(snapshots[position-1].id);}}>Previous observation</button><button disabled={position>=snapshots.length-1} onClick={()=>{setPlaying(false);setSelected(snapshots[position+1].id);}}>Next observation</button><button disabled={snapshots.length<2} onClick={()=>{if(!playing&&position===snapshots.length-1)setSelected(snapshots[0].id);setPlaying(!playing);}}>{playing?'Pause replay':'Play replay'}</button></div>
          <p role="status">HISTORICAL · {t(snapshot.asof_ms)} · {snapshot.source} · {snapshot.coverage.replaceAll('_',' ')}</p>
          {snapshot.kind==='chain'&&selectedExpiry&&<>
            <label>Recorded expiry<select value={selectedExpiry.expiry} onChange={e=>setExpiry(e.target.value)}>{snapshot.expiries.map(row=><option key={row.expiry}>{row.expiry}</option>)}</select></label>
            <p>Spot {n(snapshot.spot)} · Call OI {n(selectedExpiry.call_oi)} · Put OI {n(selectedExpiry.put_oi)} · PCR {n(selectedExpiry.pcr)}</p>
            <ChainStudies snapshot={snapshot} expiry={selectedExpiry} previous={snapshots.slice(0,position).filter((r):r is Extract<Snapshot,{kind:'chain'}>=>r.kind==='chain').at(-1)} earlier={snapshots.slice(0,position).filter((r):r is Extract<Snapshot,{kind:'chain'}>=>r.kind==='chain').at(-2)} onHistory={(side,strike)=>setOptionContract({side,strike})}/>
            {optionContract&&<form onSubmit={e=>{e.preventDefault();void action(()=>api.post(base+'/option-history',{account_id:accountId,snapshot_id:snapshot.id,expiry:selectedExpiry.expiry,strike:optionContract.strike,side:optionContract.side,from_date:from,to_date:to,interval}),'Verified contract history saved.');}}><h5>Option contract history: {optionContract.side} {n(optionContract.strike)}</h5><label>Option history from<input type="date" required value={from} onChange={e=>setFrom(e.target.value)}/></label><label>Option history to<input type="date" required value={to} onChange={e=>setTo(e.target.value)}/></label><label>Option history interval<select value={interval} onChange={e=>setIntervalChoice(e.target.value)}>{['day','5minute','15minute','60minute'].map(i=><option key={i}>{i}</option>)}</select></label><button disabled={busy||!venueEnabled||!canAcquire||!capabilities.history}>Fetch verified option history</button><button type="button" onClick={()=>setOptionContract(null)}>Cancel contract selection</button></form>}
            <HistoryChart snapshots={snapshots} expiry={selectedExpiry.expiry}/>
            <div className="research-table" role="region" aria-label="Recorded strike OI and IV table scroll area" tabIndex={0}><table><caption>Recorded strike OI and reported annual IV (%)</caption><thead><tr><th>Strike</th><th>Call OI</th><th>Put OI</th><th>Call IV</th><th>Put IV</th></tr></thead><tbody>{selectedExpiry.rows.map(row=><tr key={row.strike}><td>{n(row.strike)}</td><td>{n(row.call_oi)}</td><td>{n(row.put_oi)}</td><td>{n(row.call_iv)}</td><td>{n(row.put_iv)}</td></tr>)}</tbody></table></div>
          </>}
          {snapshot.kind==='curve'&&<>
            <h4>Futures basis and roll</h4><p>Basis = futures minus verified spot. Simple annualization uses 365 / remaining calendar days; unavailable on expiry day. It is not a financing-cost estimate or forecast. Quote timestamps must agree within 30seconds.</p>
            <div className="research-table" role="region" aria-label="Recorded futures curve table scroll area" tabIndex={0}><table><caption>Recorded futures curve · spot {n(snapshot.spot?.price)}</caption><thead><tr><th>Contract / expiry</th><th>Price</th><th>OI</th><th>Basis ₹</th><th>Basis %</th><th>Annualized %</th></tr></thead><tbody>{snapshot.contracts.map(row=><tr key={row.contract}><td>{row.contract}<br/>{row.expiry}</td><td>{n(row.price)}</td><td>{n(row.oi)}</td><td>{n(row.basis)}</td><td>{n(row.basis_pct)}</td><td>{n(row.annualized_basis_pct)}</td></tr>)}</tbody></table></div>
            <p>Deferred-contract OI share (research rollover proxy): {n(deferredOiShare(snapshot.contracts))}%. This is deferred OI / total OI across the returned curve, excluding its nearest expiry from the numerator. It does not measure contracts actually rolled or prove position migration; contract coverage can change.</p>
            {deferredOiShare(snapshot.contracts)!==null&&<meter aria-label="Deferred-contract OI share" min={0} max={100} value={deferredOiShare(snapshot.contracts)!}>{n(deferredOiShare(snapshot.contracts))}%</meter>}
            <ul>{snapshot.spreads.map(row=><li key={row.near+row.far}>{row.near} → {row.far}: far minus near {n(row.roll_spread)} ₹ ({n(row.roll_pct)}%)</li>)}</ul>
          </>}
          {snapshot.kind==='historical_oi'&&candle&&<>
            <HistoricalStudies key={snapshot.id} snapshot={snapshot} candidates={historicalSnapshots} selectedTime={candle.asof_ms}/>
            <h4>Provider historical OI · {snapshot.contract}</h4><p>{snapshot.interval} · {snapshot.from_date} to {snapshot.to_date} · IV unavailable from this provider endpoint.</p>
            <label>Historical candle<input type="range" min="0" max={snapshot.candles.length-1} value={candleIndex} onChange={e=>setCandleIndex(Number(e.target.value))}/></label>
            <p role="status">{t(candle.asof_ms)} · Close {n(candle.close)} · Volume {n(candle.volume)} · OI {n(candle.oi)}</p>
            <div className="research-actions"><button disabled={candleIndex<=0} onClick={()=>setCandleIndex(v=>v-1)}>Previous candle</button><button disabled={candleIndex>=snapshot.candles.length-1} onClick={()=>setCandleIndex(v=>v+1)}>Next candle</button></div>
          </>}
        </>}
      </section>
    </>}
    {ownerId&&providerId&&['upstox','dhan'].includes(providerId)&&capabilities.history&&<ContractHistory key={accountId+':'+underlying+':'+exchange} ownerId={ownerId} accountId={accountId} providerId={providerId} underlying={underlying} exchange={exchange} apiBase={base} allowed={canAcquire&&venueEnabled} blocked={busy} onSave={action}/>}
    {capabilities.curve&&<details><summary>Fetch provider historical futures OI</summary><p>Capture a futures curve first, then choose its currently listed contract. Up to 31calendar days per request. No continuous-contract stitching or expired-token guessing.</p>
      <form onSubmit={e=>{e.preventDefault();void action(()=>api.post(base+'/historical',{account_id:accountId,underlying,exchange,contract:historyContract,from_date:from,to_date:to,interval}),'Verified historical OI saved.');}}>
        <label>Historical futures contract<select required value={historyContract} onChange={e=>setHistoryContract(e.target.value)}><option value="">Select listed contract</option>{activeContracts.map(r=><option key={r.contract}>{r.contract}</option>)}</select></label>
        <label>From date<input type="date" required value={from} max={today()} onChange={e=>setFrom(e.target.value)}/></label><label>To date<input type="date" required value={to} max={today()} onChange={e=>setTo(e.target.value)}/></label>
        <label>Candle interval<select value={interval} onChange={e=>setIntervalChoice(e.target.value)}>{['day','5minute','15minute','60minute'].map(i=><option key={i}>{i}</option>)}</select></label><button disabled={busy||!venueEnabled||!activeContracts.some(c=>c.contract===historyContract)}>Fetch and save historical OI</button>
      </form>
    </details>}
    <SavedScreener apiBase={base} accountId={accountId} exchange={exchange} providerAllowed={venueEnabled&&canAcquire&&capabilities.chain} onSelect={(symbol,venue,identity)=>void inspect(symbol,venue,identity)}/>
    <ParticipantPositioning apiBase={base} providerId={providerId} accountId={accountId}/>
  </section>;
}

function HistoryChart({snapshots,expiry}:{snapshots:Snapshot[];expiry:string}){
  const [measure,setMeasure]=useState('pcr');const [strike,setStrike]=useState('');
  const observations=snapshots.flatMap(s=>s.kind==='chain'?s.expiries.filter(e=>e.expiry===expiry).map(e=>({time:s.asof_ms,expiry:e})):[]);
  const strikes=[...new Set(observations.flatMap(o=>o.expiry.rows.map(r=>r.strike)))].sort((a,b)=>a-b);
  const selectedStrike=strikes.includes(Number(strike))?Number(strike):strikes[0];
  const values=observations.flatMap(o=>{
    const row=o.expiry.rows.find(r=>r.strike===selectedStrike);
    const value=measure==='pcr'?o.expiry.pcr:measure==='call_oi'?o.expiry.call_oi:measure==='put_oi'?o.expiry.put_oi:measure==='call_iv'?row?.call_iv:row?.put_iv;
    return value===null||value===undefined?[]:[{time:o.time,value}];
  });
  const min=Math.min(...values.map(r=>r.time)),max=Math.max(...values.map(r=>r.time));const ceiling=Math.max(1,...values.map(r=>r.value));
  return <figure><figcaption>Recorded same-expiry history · source-time spacing, no interpolation</figcaption>
    <label>History measure<select value={measure} onChange={e=>setMeasure(e.target.value)}><option value="pcr">PCR</option><option value="call_oi">Call OI</option><option value="put_oi">Put OI</option><option value="call_iv">Reported call IV (%)</option><option value="put_iv">Reported put IV (%)</option></select></label>
    {measure.endsWith('_iv')&&<label>Historical IV strike<select value={selectedStrike??''} onChange={e=>setStrike(e.target.value)}>{strikes.map(v=><option key={v}>{v}</option>)}</select></label>}
    {values.length<2?<p>At least two valid same-expiry observations are required for this measure. Missing IV/OI is never filled.</p>:<>
      <svg viewBox="0 0 640 160" role="img" aria-label={'Recorded '+measure+' observations; dots only, no interpolation'}><line x1="16" y1="144" x2="624" y2="144" stroke="currentColor"/>{values.map((row,i)=><circle key={i} cx={16+(row.time-min)/Math.max(1,max-min)*608} cy={144-row.value/ceiling*128} r="4" fill="currentColor"><title>{t(row.time)} {n(row.value)}</title></circle>)}</svg><p>{t(min)} → {t(max)} · {measure} 0–{n(ceiling)}</p>
      <details><summary>Recorded history values</summary><ul>{values.map((row,i)=><li key={i}>{t(row.time)}: {n(row.value)}</li>)}</ul></details>
    </>}
  </figure>;
}
