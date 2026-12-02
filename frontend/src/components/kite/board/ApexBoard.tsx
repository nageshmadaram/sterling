import React, {useState, useEffect} from 'react';
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query';
import {api} from '../../../utils/api';
import './ApexBoard.css';
import {useKiteStatusCardStore} from '../../../store/useKiteStatusCardStore';

type Signal = {signal_id?:string;symbol:string;token:number;underlying:string;side:'CE'|'PE';lot_size:number;entry:string;target:string;stop:string;velocity:string;spread:string;timestamp_ms:number;sequence:number;strike?:string;expiry?:string;spot_at_signal?:string;option_bid?:string;option_ltp?:string|null;spot_ltp?:string;target_reached?:number;exit_reference?:string;targets?:string[];outcome_state?:string;last_observed_option_ltp?:string|null;last_quote_ms?:number;spot_paired_quote_ms?:number};
type ScanData = {signals:Signal[];tracked_signals?:Signal[];recent_signals:Signal[];generated:number;frames:number;rejected:number;contracts:number;stocks:number;diagnostics?:Record<string,number>};
type ScanStatus = {connection_reason?:string|null;session_expires_at_ms?:number|null;reference_stocks?:number|null;fresh_reference_stocks?:number|null;eligible_stocks?:number|null;eligible_contracts?:number|null;account_scope:string|null;session_date:string;market_phase:string;phase:string;reason:string|null;capture:{connected?:boolean;token_count?:number;sequence?:number;dropped?:number}|null;data:ScanData|null;mode:'SIGNALS';live_execution:false};
type Coverage = {state:'OBSERVED_FRAMES'|'NO_OBSERVED_FRAMES';frames:number;rejected:number;stocks:number;contracts:number;attempts:number;last_phase:string;last_reason:string|null;last_updated_ms:number;complete_session:false;diagnostics?:Record<string,number>|null};
type SignalHistory = {coverage?:Coverage|null;coverage_state?:string;historical_replay?:string;account_scope:string|null;session_date:string;state:'RECORDED'|'ACCOUNT_REQUIRED';signals:Signal[];total:number};
const base='/api/v1/apex/signals';
const pageSize=100;
const reasons:Record<string,string>={
  NO_ACTIVE_ACCOUNT:'Select or connect an active Zerodha account.',
  REAL_MARKET_DATA_REQUIRED:'Select a real Zerodha market-data account.',
  BROKER_CREDENTIALS_REQUIRED:'Broker API credentials are missing.',
  BROKER_LOGIN_REQUIRED:'Zerodha login required. Reconnect to receive live market data.',
  BROKER_SESSION_EXPIRED_OR_UNKNOWN:'The broker token is expired or its validity cannot be established. Reconnect to verify.',
  BROKER_MARKET_DATA_PERMISSION_REQUIRED:'Zerodha refused the market-data resource. Verify API subscription and permissions.',
  NO_FRESH_MARKET_FRAMES:'No fresh eligible quote frames for 90 seconds. Automatic quote-only recovery is bounded.',
  BROKER_SESSION_REJECTED:'Zerodha rejected the session. Reconnect to restore live data.',
  PAUSED_FOR_SESSION:'Scanner paused for this session. Start scanner to resume.',
  CONNECT_MARKET_DATA_ACCOUNT:'Connect your active Zerodha market-data account.',
  ACCOUNT_TRANSITION:'Previous account scanner is shutting down.',
  ACCOUNT_CHANGED:'The selected account changed during scanner startup.',
  EXISTING_APEX_CAPTURE:'An existing Apex capture is active. Stop it before starting the signal scanner.',
  CAPTURE_ENDED_OR_ACCOUNT_CHANGED:'Market-data capture ended or the selected account changed.',
  MARKET_DATA_OR_DISCOVERY_UNAVAILABLE:'Market data or instrument discovery is unavailable. Check your broker session and retry.',
  SIGNAL_STORAGE_OR_IO_UNAVAILABLE:'Signal storage or market-data I/O is unavailable. Scanner stopped; retry after resolving the fault.',
  CAPTURE_CLEANUP_REQUIRED:'Market-data capture cleanup requires operator attention.',
  closed:'Market closed.',calendar_unknown:'Exchange calendar unavailable.',
};
const stamp=(ms:number)=>new Date(ms).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata',hour12:false});
const priceValue=(v:string|number|null|undefined)=>v==null?'—':v;
const priceMove=(original:string|null|undefined,current:string|null|undefined)=>{
  if(original==null||current==null||!String(original).trim()||!String(current).trim())return null;
  const a=Number(original),b=Number(current);
  if(!Number.isFinite(a)||!Number.isFinite(b)||a<=0||b<=0)return null;
  const delta=b-a,percent=delta/a*100;
  if(!Number.isFinite(delta)||!Number.isFinite(percent))return null;
  const points=Number(delta.toFixed(2)),pct=Number(percent.toFixed(2));
  const signed=(n:number)=>(n>0?'+':'')+n.toFixed(2);
  return {points:signed(points),text:signed(points)+' ('+signed(pct)+'%)',tone:points>0?'up':points<0?'down':'flat'};
};
// A price scale, not a time series: positions derive only from verified price levels.
function ApexPriceLadder({entry,stop,targets,current,reached}:{entry:string;stop:string;targets:string[];current?:string|null;reached?:number}){
  const price=(v:string|null|undefined)=>v!=null&&String(v).trim()&&Number.isFinite(Number(v))&&Number(v)>0?Number(v):null;
  const e=price(entry),sl=price(stop),now=price(current),levels=targets.map(price);
  const values=[e,sl,now,...levels].filter((v):v is number=>v!==null);
  if(e===null||sl===null||levels.some(v=>v===null)||!values.length)return null;
  const min=Math.min(...values),max=Math.max(...values),span=max-min;
  if(!Number.isFinite(span)||span<=0)return null;
  const x=(v:number)=>12+(v-min)/span*296;
  const hit=(i:number)=>reached!=null&&reached>=i+1;
  return <svg className="apx-price-ladder" viewBox="0 0 320 38" role="img" aria-label="Option price ladder: stop, entry, observed target levels and current LTP. Positions use premium prices, not time.">
    <line x1="12" y1="23" x2="308" y2="23" className="apx-ladder-axis"/>
    <line x1={x(sl)} y1="23" x2={x(e)} y2="23" className="apx-ladder-risk"/>
    <line x1={x(e)} y1="23" x2={x(Math.max(e,...levels.filter((v):v is number=>v!==null)))} y2="23" className="apx-ladder-reward"/>
    <g className="apx-ladder-stop"><title>Stop loss {stop}</title><path d={`M ${x(sl)-3} 20 l 6 6 m 0 -6 l -6 6`} /></g>
    <g className="apx-ladder-entry"><title>Entry {entry}</title><line x1={x(e)} y1="16" x2={x(e)} y2="30"/><circle cx={x(e)} cy="23" r="3.5"/></g>
    {levels.map((v,i)=>v!==null&&<g key={i} className="apx-ladder-target" data-hit={hit(i)} data-known={reached!=null}><title>T{i+1}: {targets[i]} · {reached==null?'Unknown':hit(i)?'Observed':'Not observed'}</title><circle cx={x(v)} cy="23" r="3.5"/></g>)}
    {now!==null&&<g className="apx-ladder-current" data-tone={now>e?'up':now<e?'down':'flat'} data-current-marker="true"><title>Current option LTP {current}</title><line x1={x(now)} y1="8" x2={x(now)} y2="19"/><path d={`M ${x(now)} 19 l -4 -6 h 8 Z`}/><circle cx={x(now)} cy="7" r="3.5"/></g>}
  </svg>;
}
const forbidden=(e:unknown)=>[401,403].includes((e as {status?:number}|null)?.status??0);
type LotPreferences={enabled:boolean;minimum:number};
type SettingsResponse={account_scope:string|null;preferences:LotPreferences|null;effective:LotPreferences|null};
function ApexLotSettings({scope}:{scope:string}){
  const qc=useQueryClient();
  const settings=useQuery({queryKey:['apex-signal-settings',scope],queryFn:({signal})=>api.get<SettingsResponse>(base+'/settings',{signal}),retry:false,gcTime:0,refetchOnMount:'always'});
  const prefs=settings.isSuccess&&!settings.isError&&settings.data.account_scope===scope?settings.data.preferences:null;
  const [enabled,setEnabled]=useState(false);
  const [minimum,setMinimum]=useState('');
  useEffect(()=>{if(prefs){setEnabled(prefs.enabled);setMinimum(String(prefs.minimum));}},[prefs?.enabled,prefs?.minimum]);
  const save=useMutation({mutationFn:()=>api.post<SettingsResponse>(base+'/settings',{account_scope:scope,enabled,minimum:enabled?Number(minimum):prefs?.minimum??1000}),onSuccess:()=>{void qc.invalidateQueries({queryKey:['apex-signal-settings',scope]});void qc.invalidateQueries({queryKey:['apex-live-signals']});}});
  const valid=/^[0-9]+$/.test(minimum)&&Number.isSafeInteger(Number(minimum))&&Number(minimum)>=1&&Number(minimum)<=2147483647;
  const dirty=!!prefs&&(enabled!==prefs.enabled||(enabled&&Number(minimum)!==prefs.minimum));
  if(!prefs)return <p role="status">{settings.isError?'Settings unavailable.':'Loading strategy settings…'}</p>;
  return <form onSubmit={e=>{e.preventDefault();if((valid||!enabled)&&dirty&&!save.isPending)save.mutate();}} className="apx-settings">
    <label className="apx-check"><input type="checkbox" checked={enabled} disabled={save.isPending} onChange={e=>{save.reset();setEnabled(e.target.checked);}} />Enable minimum lot quantity</label>
    <label>Minimum units per exchange lot <input type="number" inputMode="numeric" min={1} max={2147483647} step={1} value={minimum} disabled={!enabled||save.isPending} onChange={e=>{save.reset();setMinimum(e.target.value);}} /></label>
    <small className="apx-muted">Off scans eligible stock options regardless of lot size. The exchange lot size is unchanged. Saving an active scanner preference refreshes its quote subscription.</small>
    <button type="submit" disabled={(!valid&&enabled)||!dirty||save.isPending} className="apx-primary"> {save.isPending?'Saving…':'Save settings'}</button>
    {save.isError&&<p role="alert">Settings request failed. Reopen settings to verify the saved value.</p>}
    {save.isSuccess&&save.data.account_scope===scope&&<p role="status">Preferences saved. Scanner status reflects the refreshed run.</p>}
  </form>;
}
export function ApexBoard(){
  const qc=useQueryClient();
  const [settingsOpen,setSettingsOpen]=useState(false);
  const [search,setSearch]=useState('');
  const [sideFilter,setSideFilter]=useState<'ALL'|'CE'|'PE'>('ALL');
  const [entryOnly,setEntryOnly]=useState(false);
  const [compact,setCompact]=useState(false);
  const requestLogin=useKiteStatusCardStore(state=>state.requestLogin);
  const [selection,setSelection]=useState<{date:string;offset:number}>({date:'',offset:0});
  const status=useQuery({queryKey:['apex-live-signals'],queryFn:({signal})=>api.get<ScanStatus>(base+'/status',{signal}),refetchInterval:q=>forbidden(q.state.error)?false:2000,retry:false,gcTime:0,refetchOnMount:'always'});
  const action=useMutation({mutationFn:(verb:'start'|'stop')=>api.post<ScanStatus>(base+'/'+verb,{}),onSettled:()=>{void qc.invalidateQueries({queryKey:['apex-live-signals']});}});
  const s=status.isSuccess&&status.isFetchedAfterMount&&!status.isError?status.data:undefined;
  const historyDate=selection.date||s?.session_date||'';
  const historyOffset=selection.offset;
  const history=useQuery({queryKey:['apex-signal-history',s?.account_scope,historyDate,historyOffset],queryFn:({signal})=>api.get<SignalHistory>(base+'/history?session_date='+encodeURIComponent(historyDate)+'&limit='+pageSize+'&offset='+historyOffset,{signal}),enabled:!!s?.account_scope&&!!historyDate,retry:false,gcTime:0,refetchOnMount:'always',refetchInterval:q=>forbidden(q.state.error)||historyDate!==s?.session_date||historyOffset>0?false:5000});
  // Today's durable total remains independent of the selected historical page.
  const today=s?.session_date||'';
  const currentHistory=useQuery({queryKey:['apex-signal-history',s?.account_scope,today,0],queryFn:({signal})=>api.get<SignalHistory>(base+'/history?session_date='+encodeURIComponent(today)+'&limit='+pageSize+'&offset=0',{signal}),enabled:!!s?.account_scope&&!!today,retry:false,gcTime:0,refetchOnMount:'always',refetchInterval:q=>forbidden(q.state.error)?false:5000});
  const currentSaved=currentHistory.isSuccess&&!currentHistory.isError&&currentHistory.data.account_scope===s?.account_scope&&currentHistory.data.session_date===today&&currentHistory.data.state==='RECORDED'?currentHistory.data:undefined;
  const todayTotal=currentSaved?.total;
  const coverage=currentSaved?.coverage;
  const reconnect=!!s&&[s.reason,s.connection_reason].some(reason=>['NO_ACTIVE_ACCOUNT','REAL_MARKET_DATA_REQUIRED','BROKER_CREDENTIALS_REQUIRED','BROKER_LOGIN_REQUIRED','BROKER_SESSION_EXPIRED_OR_UNKNOWN','BROKER_SESSION_REJECTED','CONNECT_MARKET_DATA_ACCOUNT'].includes(reason??''));
  const saved=history.isSuccess&&!history.isError&&history.data.account_scope===s?.account_scope&&history.data.session_date===historyDate&&history.data.state==='RECORDED'?history.data:undefined;
  const pending=action.isPending;
  const mutate=action.mutate;
  const d=s?.data;
  const active=s?.phase==='RUNNING'&&s.market_phase==='continuous'&&s.capture?.connected===true;
  const signals=active?d?.signals??[]:[];
  const canStart=!!s&&s.market_phase==='continuous'&&!!s.account_scope&&(['READY','STOPPED','UNAVAILABLE'].includes(s.phase)||(s.phase==='BLOCKED'&&['EXISTING_APEX_CAPTURE','BROKER_MARKET_DATA_PERMISSION_REQUIRED'].includes(s.reason??'')))&&!pending;
  const canStop=!!s&&['RUNNING','STARTING'].includes(s.phase)&&!pending;
  // Durable emissions are the list; the current feed only enriches matching rows.
  const identity=(row:Signal)=>row.token+':'+row.timestamp_ms+':'+row.sequence;
  const entryIds=new Set(signals.map(identity));
  const liveById=new Map([...signals,...(active?d?.tracked_signals??[]:[])].map(row=>[identity(row),row]));
  const isToday=historyDate===today;
  const recordedById=new Map((saved?.signals??[]).map(row=>[identity(row),row]));
  const trackedById=new Map((active?d?.tracked_signals??[]:[]).map(row=>[identity(row),row]));
  const recordedRows=(saved?.signals??[]).map(row=>({...row,...(isToday?liveById.get(identity(row)):undefined),spot_at_signal:row.spot_at_signal,option_ltp:row.option_ltp}));
  const recordedKeys=new Set(recordedRows.map(identity));
  // The server persists an emission before returning it as active. Show it
  // immediately on today's first page, without duplicating the history row.
  const recentRows=isToday&&historyOffset===0?Array.from(liveById.values()).filter(row=>!recordedKeys.has(identity(row))):[];
  const rows=[...recordedRows,...recentRows].sort((a,b)=>b.timestamp_ms-a.timestamp_ms||b.sequence-a.sequence);
  const query=search.trim().toLocaleLowerCase('en-IN');
  const matches=(row:Signal)=>(sideFilter==='ALL'||row.side===sideFilter)&&(!entryOnly||!isToday||entryIds.has(identity(row)))&&(!query||[row.symbol,row.underlying,row.strike??'',row.expiry??''].some(value=>String(value).toLocaleLowerCase('en-IN').includes(query)));
  const filteredRows=rows.filter(matches);
  const filteredRecent=recentRows.filter(matches);
  const filtering=!!query||sideFilter!=='ALL'||(entryOnly&&isToday);
  const clearFilters=()=>{setSearch('');setSideFilter('ALL');setEntryOnly(false);};
  const filterEmpty=<div className="apx-empty" role="status"><strong>No matching signals on this page</strong><span>Adjust the filters or check another history page.</span></div>;
  const renderSignal=(row:Signal)=>{
    const fresh=isToday&&liveById.has(identity(row));
    const value=(v:string|number|null|undefined)=>v==null?'—':v;
    const outcomes:Record<string,string>={OBSERVING:fresh?'Tracking':'Outcome unconfirmed',STOP_OBSERVED:'Stop observed',FINAL_TARGET_OBSERVED:'T4 observed',WINDOW_ENDED:'Observation ended',COVERAGE_INTERRUPTED:'Coverage interrupted'};
    const outcome=row.outcome_state?outcomes[row.outcome_state]??'Outcome unknown':'Outcome unknown';
    const entryOpen=fresh&&entryIds.has(identity(row));
    const live=fresh?liveById.get(identity(row)):undefined;
    const original=recordedById.get(identity(row))??(isToday?trackedById.get(identity(row)):undefined);
    const initialOption=original?original.option_ltp:row.last_quote_ms===row.timestamp_ms?row.option_ltp:undefined;
    const pairedSpot=live&&live.spot_paired_quote_ms!=null&&live.spot_paired_quote_ms===live.last_quote_ms?live.spot_ltp:undefined;
    const liveOption=live?.last_observed_option_ltp;
    const stockMove=priceMove(row.spot_at_signal,pairedSpot);
    const optionMove=priceMove(initialOption,liveOption);
    const entryMove=priceMove(row.entry,liveOption);
    const quoteStamp=live?.last_quote_ms!=null&&Number.isFinite(live.last_quote_ms)?stamp(live.last_quote_ms)+' IST':null;
    const targets=row.targets?.length?row.targets:[row.target];
    const quoteState=!live?'unavailable':liveOption==null||pairedSpot==null||quoteStamp==null?'partial':'observed';
    const tone=entryOpen?'good':row.outcome_state==='STOP_OBSERVED'?'danger':row.outcome_state==='COVERAGE_INTERRUPTED'?'warn':'neutral';
    return <article key={row.signal_id??identity(row)} className="apx-card" data-entry-window={entryOpen}>
      <div className="apx-card-top">
        <div className="apx-contract">
          <div className="apx-symbol-line"><strong>{row.underlying}</strong><dl className="apx-symbol-quote"><div><dt className="apx-sr-only">Current stock price (LTP)</dt><dd>{priceValue(pairedSpot)}</dd></div></dl></div>
          <dl className="apx-stock-reference"><div><dt>Stock price at signal</dt><dd>{priceValue(row.spot_at_signal)}</dd></div></dl>
          <div className="apx-contract-option">{value(row.strike)} <span className="apx-side" data-side={row.side}>{row.side}</span></div>
          <div className="apx-card-meta">{row.symbol} · Expiry {value(row.expiry)} · Lot {row.lot_size}</div>
        </div>
        <span className="apx-status" data-tone={tone}>{stamp(row.timestamp_ms)} IST · {entryOpen?'Entry window':outcome}</span>
      </div>
      <div className="apx-price-board" aria-label="Option entry and current price">
        <dl className="apx-option-hero">
          <div className="apx-entry-anchor" data-kind="entry"><dt>Entry</dt><dd>{value(row.entry)}</dd></div>
          <div className="apx-hero-primary"><dt>Current option price (LTP)</dt><dd className="apx-current-value" data-price-kind="option"><span>{priceValue(liveOption)}</span><span className="apx-entry-delta" data-tone={entryMove?.tone??'flat'} aria-label="Option points from entry">{entryMove?entryMove.points+' pts':'— pts'} <span>from entry</span></span></dd></div>
        </dl>


      </div>
      <dl className="apx-fields apx-trade-levels">
        {([['Stop loss',row.stop],['Current option bid',live?.option_bid],['Option price at signal',initialOption],...(row.exit_reference!=null?[['Observed exit bid',row.exit_reference]]:[])] as const).map(([label,v])=><div className="apx-field" data-kind={label==='Stop loss'?'stop':undefined} key={label}><dt>{label}</dt><dd>{value(v)}</dd></div>)}
      </dl>
      <div className="apx-target-line">
        <ApexPriceLadder entry={row.entry} stop={row.stop} targets={targets} current={liveOption} reached={row.target_reached}/>
        <div className="apx-target-heading"><span className="apx-muted apx-sr-only">Observed targets</span><span className="apx-muted">{row.target_reached==null?'Outcome unknown':row.target_reached===0?'None observed':'Highest: T'+row.target_reached}</span></div>
        <div role="group" aria-label="Observed target progress" className="apx-targets">
          {targets.map((target,index)=>{
            const hit=row.target_reached!=null&&row.target_reached>=index+1;
            return <div key={index} className="apx-target" data-hit={hit} data-observation={row.target_reached==null?'unknown':hit?'hit':'not-observed'}><span className="apx-target-dot" aria-hidden="true"/><span className="apx-target-label">T{index+1}{hit?' · Hit':''}</span><strong>{target}</strong></div>;
          })}
        </div>
      </div>
        <p className="apx-quote-note" data-quote-state={quoteState}><span className="apx-quote-indicator" aria-hidden="true"/><span>{quoteStamp?'Quote observed '+quoteStamp:'Live quote unavailable'}{live&&liveOption==null?' · Option LTP unavailable':''}{live&&pairedSpot==null?' · Stock quote not paired':''}{!live?' · No verified live tracking quote':''}</span></p>
        {!live&&row.last_observed_option_ltp!=null&&<p className="apx-quote-note">Last recorded option LTP: {row.last_observed_option_ltp}{row.last_quote_ms!=null&&Number.isFinite(row.last_quote_ms)?' · '+stamp(row.last_quote_ms)+' IST':''}</p>}
      <details className="apx-signal-details"><summary>Signal evidence</summary><dl className="apx-fields"><div className="apx-field"><dt>Option change from signal LTP</dt><dd className="apx-price-move" data-tone={optionMove?.tone??'flat'}>{optionMove?optionMove.text+' vs signal LTP':'—'}</dd></div><div className="apx-field"><dt>Stock change from signal price</dt><dd className="apx-price-move" data-tone={stockMove?.tone??'flat'}>{stockMove?stockMove.text+' vs signal stock price':'—'}</dd></div><div className="apx-field"><dt>Velocity at signal (points/s)</dt><dd>{value(row.velocity)}</dd></div><div className="apx-field"><dt>Spread at signal (points)</dt><dd>{value(row.spread)}</dd></div><div className="apx-field"><dt>Last observed quote (IST)</dt><dd>{row.last_quote_ms!=null&&Number.isFinite(row.last_quote_ms)?stamp(row.last_quote_ms):'—'}</dd></div></dl></details>
      <div className="apx-card-footer">Quote observations, not fills</div>
    </article>;
  };
  const statusLabel=status.isError?'Service unavailable':!s?'Checking connection':active?'Scanner active':s.market_phase==='closed'?'Market closed':s.phase?.replaceAll('_',' ')??'Unknown';
  const statusTone=active?'good':status.isError||reconnect||s?.phase==='BLOCKED'||s?.phase==='UNAVAILABLE'||s?.phase==='RUNNING'?'warn':'neutral';
  const refresh=()=>{action.reset();void status.refetch();if(s?.account_scope&&historyDate)void history.refetch();if(s?.account_scope&&today&&(historyDate!==today||historyOffset!==0))void currentHistory.refetch();};
  const count=saved?saved.total+recentRows.length:undefined;
  const displayedCount=saved?filteredRows.length:filteredRecent.length;
  return <section aria-label="Sterling Apex real-time signals" className="apex-board" data-density={compact?'compact':'comfortable'}>
    <header className="apx-header">
      <div className="apx-header-top">
        <div>
          <div className="apx-eyebrow">Stock options</div>
          <h2 className="apx-title">Apex signals</h2>
          <p className="apx-subtitle">NSE derivatives</p>
        </div>
        <span className="apx-status" data-tone={statusTone}>{statusLabel}</span>
      </div>
      <dl className="apx-metrics" aria-label="Current session overview">
        <div className="apx-metric"><dt>Generated today</dt><dd>{todayTotal??'—'}</dd></div>
        <div className="apx-metric"><dt>Entry windows</dt><dd>{active?signals.length:'—'}</dd></div>
        <div className="apx-metric"><dt>Feed connection</dt><dd>{s?.capture?.connected===true?'Connected':s?'Not connected':'—'}</dd></div>
      </dl>
      <p className="apx-mode-note">Signals only · No live execution · {today||'Session unknown'} · IST</p>
    </header>
    <div className="apx-section">
      {status.isError?<p className="apx-notice" role="alert">{forbidden(status.error)?'Sign in again to access signals.':'Signal service unavailable.'}</p>:reconnect?<div role="status" className="apx-notice"><span>{reasons[s?.connection_reason??s?.reason??'']??'Market data connection required.'}</span><button type="button" className="apx-primary" onClick={()=>requestLogin()}>Connect Zerodha</button></div>:s?.reason&&!active&&s.market_phase==='continuous'?<p className="apx-notice" role="alert">{reasons[s.reason]??'Scanner unavailable.'}</p>:null}
      <section aria-label="Generated signals" className="apx-section-content">
        <div className="apx-section-head">
          <div>
            <h3>{isToday?'Session signals':'Signal history'}</h3>
            {count!=null&&count>0&&<p className="apx-muted">{count} generated signal{count===1?'':'s'}</p>}
          </div>
          <div className="apx-toolbar">
            <label className="apx-date">History date<input aria-label="Signal history date" type="date" value={historyDate} max={s?.session_date} onChange={e=>{setEntryOnly(false);setSelection({date:e.target.value,offset:0});}} /></label>
            <button type="button" disabled={isToday&&historyOffset===0||!today} onClick={()=>{setEntryOnly(false);setSelection({date:'',offset:0});}}>Today</button>
          </div>
        </div>
        {!!s?.account_scope&&<div className="apx-filter-panel">
          <label className="apx-search">Search loaded signals<input type="search" value={search} placeholder="Stock, symbol, strike, expiry" onChange={e=>setSearch(e.target.value)} /></label>
          <div className="apx-filter-row">
            <div role="group" aria-label="Option side" className="apx-segment">
              {(['ALL','CE','PE'] as const).map(side=><button type="button" key={side} aria-pressed={sideFilter===side} onClick={()=>setSideFilter(side)}>{side==='ALL'?'All':side}</button>)}
            </div>
            {isToday&&<button type="button" aria-pressed={entryOnly} className="apx-toggle" onClick={()=>setEntryOnly(v=>!v)}>Entry windows only</button>}
            <button type="button" aria-pressed={compact} className="apx-toggle" onClick={()=>setCompact(v=>!v)}>Compact view</button>
            {filtering&&<button type="button" onClick={clearFilters}>Clear filters</button>}
          </div>
          <p className="apx-filter-note apx-muted">{filtering?displayedCount+' matching on this page · ':''}Filters apply to loaded signals only.</p>
        </div>}
        {!s?.account_scope?<div className="apx-empty" role="status">{status.isPending?'Loading signals…':'No signal account selected.'}</div>:history.isError?<><p className="apx-notice" role="alert">Recorded signals unavailable.</p><div className="apx-list">{filteredRecent.map(renderSignal)}</div></>:history.isPending?<>{recentRows.length?(filteredRecent.length?<div className="apx-list">{filteredRecent.map(renderSignal)}</div>:filterEmpty):<p className="apx-empty" role="status">Loading signals…</p>}</>:saved?<>
          {rows.length?(filteredRows.length?<div className="apx-list">{filteredRows.map(renderSignal)}</div>:filterEmpty):<div role="status" className="apx-empty">
            <span className="apx-empty-icon" aria-hidden="true"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><path d="M12 12l6-6"/></svg></span>
            <strong>No signals generated</strong><div>{isToday?(active?'Monitoring for qualifying opportunities.':s?.market_phase==='closed'?'Market closed.':'Live scanner not currently receiving verified quotes.'):'No recorded signals for this date.'}</div>{saved.coverage?.state!=='OBSERVED_FRAMES'&&<div>Market coverage is not established for this session.</div>}
          </div>}
          {(historyOffset>0||historyOffset+pageSize<saved.total)&&<div className="apx-pagination"><button type="button" disabled={!historyOffset} onClick={()=>setSelection({date:historyDate,offset:Math.max(0,historyOffset-pageSize)})}>Previous page</button><span className="apx-muted">Page {Math.floor(historyOffset/pageSize)+1}</span><button type="button" disabled={historyOffset+pageSize>=saved.total} onClick={()=>setSelection({date:historyDate,offset:historyOffset+pageSize})}>Next page</button></div>}
        </>:<p className="apx-empty" role="status">Signal history unavailable for this account.</p>}
      </section>
    </div>
    <details className="apx-disclosure" onToggle={e=>setSettingsOpen(e.currentTarget.open)}>
      <summary>Strategy settings</summary>
      <div className="apx-disclosure-body">
        <p className="apx-muted">Configure the stock-option universe for the selected account.</p>
        {settingsOpen&&(s?.account_scope?<ApexLotSettings key={s.account_scope} scope={s.account_scope} />:<p>Select a real market-data account.</p>)}
      </div>
    </details>
    <details className="apx-disclosure">
      <summary>Diagnostics</summary>
      <div className="apx-disclosure-body apx-diagnostics">
        <p>Scanner: {s?.phase?.replaceAll('_',' ')??'Unknown'} · Feed: {s?.capture?.connected?'Connected':'Not connected'}</p>
        <p>Market: {s?.market_phase??'Unknown'} · Session: {today||'—'}</p>
        <p>Active: {active?signals.length:'—'} · Generated today: {todayTotal??'—'}</p>
        <p>Stocks: {coverage?.stocks??d?.stocks??'—'} · Contracts: {coverage?.contracts??d?.contracts??'—'} · Frames: {coverage?.frames??d?.frames??'—'} · Rejected: {coverage?.rejected??d?.rejected??'—'}</p>
        <p>Fresh references: {s?.fresh_reference_stocks??'—'} / {s?.reference_stocks??'—'} · Eligible stocks: {s?.eligible_stocks??'—'} · Eligible contracts: {s?.eligible_contracts??'—'}</p>
        {(coverage?.diagnostics??d?.diagnostics)&&<dl className="apx-diagnostic-list">{Object.entries(coverage?.diagnostics??d?.diagnostics??{}).sort(([a],[b])=>a.localeCompare(b)).map(([key,count])=><React.Fragment key={key}><dt>{key.replaceAll('_',' ')}</dt><dd>{count}</dd></React.Fragment>)}</dl>}
        {coverage?.last_reason&&<p>Last recorded reason: {reasons[coverage.last_reason]??coverage.last_reason}</p>}
        {s?.session_expires_at_ms!=null&&<p>Broker token window ends: {new Date(s.session_expires_at_ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST</p>}
        {action.isError&&<p role="alert" className="apx-notice">Scanner request failed.</p>}
        <div className="apx-actions">
          <button type="button" disabled={!canStart} onClick={()=>mutate('start')}>Start scanner</button>
          <button type="button" disabled={!canStop} onClick={()=>mutate('stop')}>Stop scanner</button>
          <button type="button" onClick={refresh} disabled={status.isFetching||history.isFetching||currentHistory.isFetching}>{status.isFetching||history.isFetching||currentHistory.isFetching?'Refreshing…':'Refresh'}</button>
        </div>
        <p className="apx-mode-note">Quote-derived signals, not orders or fills. Unknown prices and outcomes are shown as —. Historical coverage may be incomplete.</p>
      </div>
    </details>
  </section>;
}
