import React, {useEffect, useState} from 'react';
import {useQuery, useQueryClient} from '@tanstack/react-query';
import {useKiteStatus} from '../../../hooks/useKite';
import {useIsSimulation} from '../../../store/useViewStore';
import {api} from '../../../utils/api';

const SEGMENTS = ['NSE','MF','MCX','BCD','NCO','NFO','BSE','CDS','BFO'];
type Config = {mode:'auto'|'custom';segments:string[];include:string[];exclude:string[]};
type Instrument = {key:string;symbol:string;name:string;segments:string[];kind:string;default_selected:boolean;option_eligible:boolean;quote_supported:boolean;selected:boolean;scanner_exclusion:string|null};
type Universe = {config:Config;revision:string;selected_count:number;catalog_count:number;option_eligible_count:number;match_count:number;coverage:Record<string,{available:boolean;master_rows:number}>;items:Instrument[];unavailable_saved_keys:string[]};
type Scan = {selected_count:number;scanner_count:number;fresh_count:number;buy_count:number;sell_count:number;watch_count:number;market_open:boolean;reason:string|null;watches:{key:string;symbol:string;watch_side:string;ltp:number;stop:number;target:number;reward_risk:number}[]};

export function StepUpUniversePane() {
  const broker = useKiteStatus();
  const sim = useIsSimulation();
  const accountId = (broker.data as {account_id?:string|null}|undefined)?.account_id ?? '';
  const enabled = !sim && !!accountId && broker.data?.connected===true;
  return enabled ? <AccountUniverse key={accountId} accountId={accountId}/> : <p className="stepup-next-message">Connect a real Kite account to discover and edit its universe.</p>;
}

function AccountUniverse({accountId}:{accountId:string}) {
  const qc=useQueryClient();
  const [search,setSearch]=useState('');
  const [segment,setSegment]=useState('');
  const [offset,setOffset]=useState(0);
  const [draft,setDraft]=useState<Config|null>(null);
  const [revision,setRevision]=useState('');
  const [saving,setSaving]=useState(false);
  const [error,setError]=useState('');
  const [scanEnabled,setScanEnabled]=useState(false);
  const params=new URLSearchParams({account_id:accountId,search,segment,offset:String(offset),limit:'100'});
  const q=useQuery<Universe>({queryKey:['stepup-universe',accountId,search,segment,offset],
    queryFn:({signal})=>api.get<Universe>('/api/v1/stepup/universe?'+params,{signal}),
    retry:false,staleTime:30000});
  useEffect(()=>{if(q.data && !draft){setDraft(q.data.config);setRevision(q.data.revision);}},[q.data,draft]);
  const scan=useQuery<Scan>({queryKey:['stepup-dynamic-scan',accountId],
    queryFn:({signal})=>api.get<Scan>('/api/v1/stepup/dynamic-scan?'+new URLSearchParams({account_id:accountId}),{signal}),
    enabled:scanEnabled,retry:false,refetchInterval:15000,gcTime:0});
  const checked=(r:Instrument)=>!!draft && !draft.exclude.includes(r.key) &&
    r.segments.some(s=>draft.segments.includes(s)) &&
    (draft.include.includes(r.key)||(draft.mode==='auto'&&r.default_selected));
  const toggle=(r:Instrument)=>{
    if(!draft)return;
    const on=checked(r);
    const include=new Set(draft.include),exclude=new Set(draft.exclude);
    if(on){include.delete(r.key);exclude.add(r.key);}
    else{exclude.delete(r.key);include.add(r.key);}
    setDraft({...draft,include:[...include],exclude:[...exclude]});
  };
  const save=async()=>{
    if(!draft)return;
    setSaving(true);setError('');
    try{
      const result=await api.put<Universe>('/api/v1/stepup/universe?'+new URLSearchParams({account_id:accountId}),{config:draft,expected_revision:revision});
      setDraft(result.config);setRevision(result.revision);
      await qc.invalidateQueries({queryKey:['stepup-universe',accountId]});
      await qc.invalidateQueries({queryKey:['stepup-dynamic-scan',accountId]});
    }catch(e){setError(e instanceof Error?e.message:'Universe save failed. Reload before retrying.');}
    finally{setSaving(false);}
  };
  return <div className="stepup-panel">
    <div className="stepup-panel-head"><span className="stepup-panel-title">DYNAMIC INSTRUMENT UNIVERSE</span>
      <span className="stepup-panel-count">{q.data?.selected_count??'—'} saved · {q.data?.catalog_count??'—'} discovered</span></div>
    <p className="stepup-next-message">Auto includes broker-discovered F&amp;O underlyings and all listed indices. Custom starts from explicit selections. Changes apply to the dynamic research scanner after saving.</p>
    <div className="stepup-controls">
      <button type="button" className="stepup-btn" disabled={!draft||saving} aria-pressed={draft?.mode==='auto'} onClick={()=>draft&&setDraft({...draft,mode:'auto'})}>Auto F&amp;O + indices</button>
      <button type="button" className="stepup-btn" disabled={!draft||saving} aria-pressed={draft?.mode==='custom'} onClick={()=>draft&&setDraft({...draft,mode:'custom'})}>Custom</button>
      <button type="button" className="stepup-btn" disabled={!draft||saving} onClick={()=>{setDraft({mode:'auto',segments:[...SEGMENTS],include:[],exclude:[]});}}>Reset to auto</button>
      <button type="button" className="stepup-btn" disabled={!q.data||saving} onClick={()=>{void q.refetch().then(result=>{if(result.data){setDraft(result.data.config);setRevision(result.data.revision);setError('');}});}}>Reload</button>
      <button type="button" className="stepup-btn" disabled={!draft||saving} onClick={()=>void save()}>{saving?'Saving…':'Save universe'}</button>
    </div>
    <div className="stepup-controls" aria-label="Enabled segments">
      {SEGMENTS.map(s=><label key={s}><input type="checkbox" disabled={!draft||saving}
        checked={draft?.segments.includes(s)??false} onChange={e=>draft&&setDraft({...draft,segments:e.target.checked?[...draft.segments,s]:draft.segments.filter(v=>v!==s)})}/>
        {s} {q.data?.coverage[s]?.available===false?'(unavailable)':''}</label>)}
    </div>
    <div className="stepup-controls">
      <input className="stepup-input" type="search" placeholder="Search stocks, indices, families…" value={search} onChange={e=>{setSearch(e.target.value);setOffset(0);}}/>
      <select className="stepup-input" value={segment} onChange={e=>{setSegment(e.target.value);setOffset(0);}}><option value="">All segments</option>{SEGMENTS.map(s=><option key={s}>{s}</option>)}</select>
      <span>{q.data?.option_eligible_count??'—'} option-eligible saved</span>
    </div>
    {q.isError&&<p role="alert">Instrument master unavailable. No fixed-list fallback.</p>}
    {q.isFetching&&<p>Loading broker catalog…</p>}
    {error&&<p role="alert">{error}</p>}
    {!!q.data?.unavailable_saved_keys.length&&<p role="status">{q.data.unavailable_saved_keys.length} saved identities unavailable in the current master; not silently substituted.</p>}
    <div className="stepup-table-wrap"><table className="stepup-table">
      <thead><tr><th>Include</th><th>Instrument</th><th>Segments</th><th>Type</th><th>Options</th><th>Next scanner</th></tr></thead>
      <tbody>{q.data?.items.map(r=><tr key={r.key}><td><input type="checkbox" aria-label={'Include '+r.key} checked={checked(r)} disabled={!draft||saving||!r.segments.some(s=>draft.segments.includes(s))} onChange={()=>toggle(r)}/></td>
        <td><strong>{r.symbol}</strong><span className="stepup-sub">{r.key} · {r.name}</span></td><td>{r.segments.join(', ')}</td><td>{r.kind}</td><td>{r.option_eligible?'Paired CE/PE':r.quote_supported?'Context only':'Catalog only'}</td><td>{r.scanner_exclusion==='SEGMENT_SESSION_NOT_VALIDATED'?'Session pending':r.scanner_exclusion?'Context only':'Eligible'}</td></tr>)}</tbody>
    </table></div>
    <div className="stepup-controls"><button className="stepup-btn" disabled={offset===0} onClick={()=>setOffset(Math.max(0,offset-100))}>Previous</button>
      <span>{offset+1}–{offset+(q.data?.items.length??0)} / {q.data?.match_count??0}</span>
      <button className="stepup-btn" disabled={!q.data||offset+100>=q.data.match_count} onClick={()=>setOffset(offset+100)}>Next</button></div>
    <div className="stepup-panel-head"><span className="stepup-panel-title">DYNAMIC NEXT RESEARCH SCANNER</span>
      <button type="button" className="stepup-btn" onClick={()=>setScanEnabled(!scanEnabled)}>{scanEnabled?'Stop scan':'Start scan'}</button></div>
    <p className="stepup-next-message">Selected equity-session cash references with paired options are scanned. Other segments are discoverable and editable, but need separate session and strategy validation. No orders or executable option signals.</p>
    {scanEnabled&&scan.isError&&<p role="alert">Dynamic scan unavailable.</p>}
    {scanEnabled&&scan.data&&<><div className="stepup-next-metrics">
      <div><span>Scanner universe</span><strong>{scan.data.scanner_count}/{scan.data.selected_count}</strong></div>
      <div><span>Fresh observations</span><strong>{scan.data.fresh_count}</strong></div>
      <div><span>BUY states</span><strong>{scan.data.buy_count}</strong></div>
      <div><span>SELL states</span><strong>{scan.data.sell_count}</strong></div>
      <div><span>Research watches</span><strong>{scan.data.watch_count}</strong></div>
    </div><p role="status">{scan.data.reason??(scan.data.market_open?'Observing rolling price structure; warm-up required.':'Equity session closed.')}</p>
    <div className="stepup-table-wrap"><table className="stepup-table"><thead><tr><th>Instrument</th><th>Watch</th><th>LTP</th><th>Stop</th><th>Target</th><th>R/R</th></tr></thead>
      <tbody>{scan.data.watches.map(r=><tr key={r.key}><td>{r.key}</td><td>{r.watch_side}</td><td>{r.ltp.toFixed(2)}</td><td>{r.stop.toFixed(2)}</td><td>{r.target.toFixed(2)}</td><td>{r.reward_risk.toFixed(2)}</td></tr>)}</tbody></table></div></>}
  </div>;
}
