import React, {useEffect, useRef, useState} from 'react';
import {useQuery, useQueryClient} from '@tanstack/react-query';
import {useKiteStatus} from '../../../hooks/useKite';
import {useIsSimulation} from '../../../store/useViewStore';
import {api} from '../../../utils/api';

const SEGMENTS = ['NSE','NFO','BSE','BFO'];
type Config = {mode:'auto'|'custom';segments:string[];include:string[];exclude:string[]};
type Instrument = {key:string;symbol:string;name:string;segments:string[];kind:string;default_selected:boolean;option_eligible:boolean;quote_supported:boolean;selected:boolean;scanner_exclusion:string|null};
type Universe = {config:Config;revision:string;selected_count:number;catalog_count:number;option_eligible_count:number;match_count:number;coverage:Record<string,{available:boolean;master_rows:number}>;items:Instrument[];unavailable_saved_keys:string[]};
type OptionPreview = {status:string;reason:string;contract:{key:string;strike:number;expiry:string;lot_size:number}|null;bid?:number;ask?:number;one_lot_cash_inr?:number;round_trip_friction_inr?:number};
type Watch = {option_preview?:OptionPreview;key:string;symbol:string;watch_side:string;ltp:number;stop:number;target:number;reward_risk:number;sector?:string|null;market_state?:string;sector_state?:string;qualification_reason?:string;decisions?:Record<string,{qualified:boolean;reason:string}>};
type Breadth = {expected:number;fresh:number;buy:number;sell:number;neutral:number;missing:number;coverage:number|null;majority:number|null;admitted_side:'BUY'|'SELL'|null;reason:string;persistence_seconds:number};
type Sector = Breadth & {sector:string;watches:Watch[]};
type Unified = {raw_watches:Watch[];lanes:Record<string,Watch[]>;qualified_counts:Record<string,number>};
type Scan = {unified:Unified;selected_count:number;scanner_count:number;reference_count:number;fresh_count:number;buy_count:number;sell_count:number;watch_count:number;market_open:boolean;reason:string|null;watches:Watch[];market_breadth:Breadth;sector_results:Sector[];sector_mapping_coverage:number|null;classification_issue:string|null;identity_quarantined:number;candidate_venues:Record<string,number>};
const sideLabel = (side: Breadth['admitted_side'])=>side==='BUY'?'CE only':side==='SELL'?'PE only':'Wait';
const percentage=(v:number|null)=>v==null?'—':(v*100).toFixed(1)+'%';

export function StepUpUniversePane({research=false}:{research?:boolean}={}) {
  const broker = useKiteStatus();
  const sim = useIsSimulation();
  const accountId = (broker.data as {account_id?:string|null}|undefined)?.account_id ?? '';
  const enabled = !sim && !!accountId && broker.data?.connected===true;
  return enabled ? <AccountUniverse key={accountId+String(research)} accountId={accountId} research={research}/> : <p className="stepup-next-message">Connect a real Kite account to discover and edit its universe.</p>;
}

function AccountUniverse({accountId,research}:{accountId:string;research:boolean}) {
  const qc=useQueryClient();
  const [search,setSearch]=useState('');
  const [segment,setSegment]=useState('');
  const [offset,setOffset]=useState(0);
  const [draft,setDraft]=useState<Config|null>(null);
  const [revision,setRevision]=useState('');
  const [saving,setSaving]=useState(false);
  const [error,setError]=useState('');
  const [scanEnabled,setScanEnabled]=useState(false);
  const [mode,setMode]=useState<'market'|'sector'|'unified'>('unified');
  const [classification,setClassification]=useState('');
  const [classificationName,setClassificationName]=useState('');
  const [classificationUrl,setClassificationUrl]=useState('');
  const [loadingClassification,setLoadingClassification]=useState(false);
  const [draggingClassification,setDraggingClassification]=useState(false);
  const classificationInput=useRef<HTMLInputElement>(null);
  const classificationBusy=useRef(false);
  const [importing,setImporting]=useState(false);
  const [importStatus,setImportStatus]=useState('');
  const params=new URLSearchParams({account_id:accountId,search,segment,offset:String(offset),limit:'100'});
  const q=useQuery<Universe>({queryKey:['stepup-universe',accountId,search,segment,offset],
    queryFn:({signal})=>api.get<Universe>('/api/v1/stepup/universe?'+params,{signal}),
    retry:false,staleTime:30000});
  useEffect(()=>{if(q.data && !draft){setDraft(q.data.config);setRevision(q.data.revision);}},[q.data,draft]);
  const scan=useQuery<Scan>({queryKey:['stepup-dynamic-scan',accountId,mode],
    queryFn:({signal})=>api.get<Scan>('/api/v1/stepup/dynamic-scan?'+new URLSearchParams({account_id:accountId,mode,source:'experimental'}),{signal}),
    enabled:research&&scanEnabled,retry:false,refetchInterval:15000,gcTime:0});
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
      await qc.invalidateQueries({queryKey:['stepup-original-scan',accountId]});
    }catch(e){setError(e instanceof Error?e.message:'Universe save failed. Reload before retrying.');}
    finally{setSaving(false);}
  };
  const parseClassification=(text:string)=>{
    const clean=text.replace(/^\uFEFF/,'');
    if(new TextEncoder().encode(clean).byteLength>8*1024*1024)throw new Error('Classification exceeds 8 MiB.');
    let document:unknown;
    try { document=JSON.parse(clean); }
    catch(e){throw new Error('Invalid JSON: '+(e instanceof Error?e.message:'Unable to parse document'));}
    if(!document||typeof document!=='object'||Array.isArray(document))throw new Error('Expected a JSON classification object.');
    const d=document as {source?:unknown;known_at?:unknown;valid_until?:unknown;rows?:unknown};
    if(typeof d.source!=='string'||typeof d.known_at!=='string'||typeof d.valid_until!=='string'||!Array.isArray(d.rows)||d.rows.length<1||d.rows.length>50000)
      throw new Error('Expected source, known_at, valid_until and 1–50,000 rows.');
    return {document,rowCount:d.rows.length};
  };
  const prepareClassification=async(read:()=>Promise<string>,name:string)=>{
    if(classificationBusy.current)return;
    classificationBusy.current=true;
    setLoadingClassification(true);setImportStatus('');setClassification('');setClassificationName('');
    try {
      const text=await read();
      if(new TextEncoder().encode(text).byteLength>8*1024*1024)throw new Error('Classification exceeds 8 MiB.');
      const {rowCount}=parseClassification(text);
      setClassification(text.replace(/^\uFEFF/,''));setClassificationName(name);
      setImportStatus(rowCount.toLocaleString('en-IN')+' rows parsed. Select Import classification to validate and save.');
    }catch(e){setImportStatus(e instanceof Error?e.message:'Unable to read classification.');}
    finally{classificationBusy.current=false;setLoadingClassification(false);}
  };
  const loadClassificationFile=(file:File)=>{
    if(!/\.json$/i.test(file.name)||file.size>8*1024*1024){
      if(!classificationBusy.current){setClassification('');setClassificationName('');setImportStatus('Choose one JSON file, at most 8 MiB. Extract ZIP files first.');}
      return;
    }
    void prepareClassification(async()=>new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()),file.name);
  };
  const loadClassificationUrl=()=>{
    const url=classificationUrl.trim();
    if(!url)return;
    void prepareClassification(async()=>{
      const document=await api.post<unknown>('/api/v1/stepup/classification-url?'+new URLSearchParams({account_id:accountId}),{url});
      return JSON.stringify(document);
    },'URL document');
  };
  const importClassification=async()=>{
    if(classificationBusy.current)return;
    classificationBusy.current=true;
    setImporting(true);setImportStatus('');
    try {
      const {document}=parseClassification(classification);
      const result=await api.put<{row_count:number;valid_until:string}>('/api/v1/stepup/classification?'+new URLSearchParams({account_id:accountId}),document);
      setImportStatus('Classification saved · '+result.row_count.toLocaleString('en-IN')+' rows · valid until '+result.valid_until+'. Source supplied by operator; not independently verified.');
      setClassification('');setClassificationName('');
      await qc.invalidateQueries({queryKey:['stepup-dynamic-scan',accountId]});
      await qc.invalidateQueries({queryKey:['stepup-original-scan',accountId]});
    } catch(e){setImportStatus(e instanceof Error?e.message:'Classification import failed');}
    finally{classificationBusy.current=false;setImporting(false);}
  };
  return <div className="stepup-panel">
    <div className="stepup-panel-head"><span className="stepup-panel-title">DYNAMIC INSTRUMENT UNIVERSE</span>
      <span className="stepup-panel-count">{q.data?.selected_count??'—'} saved · {q.data?.catalog_count??'—'} discovered</span></div>
    <p className="stepup-next-message">Auto includes broker-discovered equity F&amp;O underlyings and indices. NSE preferred; BSE-exclusive opportunities retained. Editable selections affect candidates, not the full-market breadth reference.</p>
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
    <details><summary>Import security and sector classification</summary>
      <p>JSON document: source, known_at, valid_until, rows (key, isin, sector). Use an authoritative dated listing; no guessed sectors.</p>
      <div className="stepup-controls" style={{border:'1px dashed currentColor',padding:12,borderRadius:8,outline:draggingClassification?'2px solid currentColor':undefined}}
        onDragOver={e=>{e.preventDefault();if(!loadingClassification&&!importing){e.dataTransfer.dropEffect='copy';setDraggingClassification(true);}}}
        onDragLeave={()=>setDraggingClassification(false)}
        onDrop={e=>{e.preventDefault();setDraggingClassification(false);if(loadingClassification||importing)return;if(e.dataTransfer.files.length===1)loadClassificationFile(e.dataTransfer.files[0]);else {setClassification('');setClassificationName('');setImportStatus('Drop exactly one JSON file.');}}}>
        <input ref={classificationInput} type="file" accept=".json,application/json" aria-label="Choose classification JSON file" hidden
          disabled={loadingClassification||importing} onChange={e=>{const file=e.target.files?.[0];e.target.value='';if(file)loadClassificationFile(file);}}/>
        <button type="button" className="stepup-btn" disabled={loadingClassification||importing} onClick={()=>classificationInput.current?.click()}>Upload JSON file</button>
        <span>{draggingClassification?'Drop JSON here':'or drag and drop a JSON file here (max 8 MiB)'}</span>
      </div>
      <div className="stepup-controls">
        <input className="stepup-input" type="url" aria-label="Classification JSON URL" placeholder="https://raw.githubusercontent.com/…/classification.json" value={classificationUrl} disabled={loadingClassification||importing} onChange={e=>setClassificationUrl(e.target.value)}/>
        <button type="button" className="stepup-btn" disabled={!classificationUrl.trim()||loadingClassification||importing} onClick={loadClassificationUrl}>Load URL</button>
      </div>
      <p className="stepup-sub">URL import supports public direct JSON links from raw.githubusercontent.com and gist.githubusercontent.com. Other hosts: download the file and upload it. URL loading never saves automatically.</p>
      <label>Or paste classification JSON
        <textarea aria-label="Classification JSON" value={classification} disabled={loadingClassification||importing} onChange={e=>{setClassification(e.target.value);setClassificationName('');setImportStatus('');}} rows={5}/>
      </label>
      {classificationName&&<p>Loaded: {classificationName}</p>}
      <button type="button" className="stepup-btn" disabled={!classification.trim()||loadingClassification||importing} onClick={()=>void importClassification()}>{importing?'Importing…':loadingClassification?'Loading…':'Import classification'}</button>
      <p role="status">{importStatus}</p>
    </details>
    {research&&<>
    <div className="stepup-panel-head"><span className="stepup-panel-title">DYNAMIC NEXT RESEARCH SCANNER</span>
      <button type="button" className="stepup-btn" onClick={()=>setScanEnabled(!scanEnabled)}>{scanEnabled?'Stop scan':'Start scan'}</button></div>
    <div className="stepup-controls" aria-label="Breadth policy">
      <button type="button" className="stepup-btn" aria-pressed={mode==='unified'} onClick={()=>setMode('unified')}>Unified · Adaptive</button>
      <button type="button" className="stepup-btn" aria-pressed={mode==='market'} onClick={()=>setMode('market')}>V1 · Market top 5</button>
      <button type="button" className="stepup-btn" aria-pressed={mode==='sector'} onClick={()=>setMode('sector')}>V2 · Sector top 2</button>
    </div>
    <p className="stepup-next-message">NSE/BSE equity sessions only. One vote per economic identity; indices are context/candidates, not duplicate stock votes. Sector mode requires dated membership and blocks strong opposing market direction. Option quotes are research previews, not executable signals.</p>
    {scanEnabled&&scan.isError&&<p role="alert">Dynamic scan unavailable.</p>}
    {scanEnabled&&!scan.isError&&scan.data&&<><div className="stepup-next-metrics">
      <div><span>Scanner universe</span><strong>{scan.data.scanner_count} unique</strong></div>
      <div><span>Market breadth coverage</span><strong>{scan.data.fresh_count}/{scan.data.reference_count}</strong></div>
      <div><span>BUY states</span><strong>{scan.data.buy_count}</strong></div>
      <div><span>SELL states</span><strong>{scan.data.sell_count}</strong></div>
      <div><span>Research watches</span><strong>{scan.data.watch_count}</strong></div>
    </div>
    <div className="stepup-next-metrics">
      <div><span>Market breadth</span><strong>{scan.data.market_breadth.admitted_side==='BUY'?'Bullish':scan.data.market_breadth.admitted_side==='SELL'?'Bearish':'No confirmed trend'}</strong></div>
      <div><span>Majority</span><strong>{percentage(scan.data.market_breadth.majority)}</strong></div>
      <div><span>Neutral / missing</span><strong>{scan.data.market_breadth.neutral} / {scan.data.market_breadth.missing}</strong></div>
      <div><span>NSE / BSE candidates</span><strong>{scan.data.candidate_venues.NSE} / {scan.data.candidate_venues.BSE}</strong></div>
    </div>
    {!!scan.data.identity_quarantined&&<p role="status">{scan.data.identity_quarantined} ambiguous F&amp;O listings quarantined pending identity reconciliation.</p>}
    {mode==='unified'&&<>
      <div className="stepup-next-metrics"><div><span>Raw CE/PE watches</span><strong>{scan.data.unified.raw_watches.length}</strong></div><div><span>Adaptive qualified</span><strong>{scan.data.unified.qualified_counts.unified}</strong></div><div><span>Sector mapping</span><strong>{percentage(scan.data.sector_mapping_coverage)}</strong></div></div>
      <p className="stepup-next-message">Adaptive qualification is a research hypothesis. Raw watches are not trade recommendations; missing context blocks adaptive qualification. No executable option signals.</p>
      {scan.data.classification_issue&&<p role="alert">{scan.data.classification_issue}</p>}
      <div className="stepup-table-wrap"><table className="stepup-table"><thead><tr><th>Research policy</th><th>Qualified watches</th></tr></thead><tbody>{Object.entries(scan.data.unified.qualified_counts).map(([p,n])=><tr key={p}><td>{p}</td><td>{n}</td></tr>)}</tbody></table></div>
      <div className="stepup-table-wrap"><table className="stepup-table"><thead><tr><th>Raw watch</th><th>Side</th><th>Market</th><th>Sector</th><th>Adaptive decision</th></tr></thead><tbody>{scan.data.unified.raw_watches.map(w=><tr key={w.key}><td>{w.key}</td><td>{w.watch_side}</td><td>{w.market_state}</td><td>{w.sector_state}</td><td>{w.decisions?.unified.qualified?'Qualified':'Wait'} · {w.decisions?.unified.reason}</td></tr>)}</tbody></table></div>
    </>}
    {mode==='sector'&&<><p>Sector mapping coverage: {percentage(scan.data.sector_mapping_coverage)}</p>
      {scan.data.classification_issue&&<p role="alert">{scan.data.classification_issue}</p>}
      <div className="stepup-table-wrap"><table className="stepup-table"><thead><tr><th>Sector</th><th>Buy</th><th>Sell</th><th>Coverage</th><th>Direction</th><th>Top 2</th></tr></thead>
      <tbody>{scan.data.sector_results.map(s=><tr key={s.sector}><td>{s.sector}</td><td>{s.buy}</td><td>{s.sell}</td><td>{s.fresh}/{s.expected}</td><td title={s.reason}>{sideLabel(s.admitted_side)}</td><td>{s.watches.map(w=>w.symbol).join(', ')||'—'}</td></tr>)}</tbody></table></div>
    </>}
    <p role="status">{scan.data.reason??(scan.data.market_open?'Observing rolling price structure; warm-up required.':'Equity session closed.')}</p>
    <div className="stepup-table-wrap"><table className="stepup-table"><thead><tr><th>Instrument</th><th>Sector</th><th>Watch</th><th>LTP</th><th>Stop</th><th>Target</th><th>R/R</th>{mode==='unified'&&<th>Observed option / costs</th>}</tr></thead>
      <tbody>{scan.data.watches.map(r=><tr key={r.key}><td>{r.key}</td><td>{r.sector??"—"}</td><td>{r.watch_side}</td><td>{r.ltp.toFixed(2)}</td><td>{r.stop.toFixed(2)}</td><td>{r.target.toFixed(2)}</td><td>{r.reward_risk.toFixed(2)}</td>{mode==='unified'&&<td>{r.option_preview?.contract?.key??'—'}<span className="stepup-sub">{r.option_preview?.status==='OBSERVED_DEPTH'?`Bid ${r.option_preview.bid?.toFixed(2)} · Ask ${r.option_preview.ask?.toFixed(2)} · Lot ${r.option_preview.contract?.lot_size}`:r.option_preview?.reason??'Awaiting option evidence'}</span>{r.option_preview?.status==='OBSERVED_DEPTH'&&<span className="stepup-sub">One-lot cash ₹{r.option_preview.one_lot_cash_inr?.toFixed(2)} · modeled friction ₹{r.option_preview.round_trip_friction_inr?.toFixed(2)}</span>}</td>}</tr>)}</tbody></table></div></>}
    </>}
  </div>;
}
