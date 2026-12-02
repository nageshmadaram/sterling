import React, {useState, useEffect} from 'react';
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query';
import {api} from '../../../utils/api';
import {k} from '../../../styles/kiteUI';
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
  return <form onSubmit={e=>{e.preventDefault();if((valid||!enabled)&&dirty&&!save.isPending)save.mutate();}} style={{display:'grid',gap:10,maxWidth:420}}>
    <label style={{display:'flex',gap:8,alignItems:'center'}}><input type="checkbox" checked={enabled} disabled={save.isPending} onChange={e=>{save.reset();setEnabled(e.target.checked);}} />Enable minimum lot quantity</label>
    <label>Minimum units per exchange lot <input type="number" inputMode="numeric" min={1} max={2147483647} step={1} value={minimum} disabled={!enabled||save.isPending} onChange={e=>{save.reset();setMinimum(e.target.value);}} style={{width:'100%',boxSizing:'border-box'}} /></label>
    <small style={{color:k.dim}}>Off scans eligible stock options regardless of lot size. The exchange lot size is unchanged. Saving an active scanner preference refreshes its quote subscription.</small>
    <button type="submit" disabled={(!valid&&enabled)||!dirty||save.isPending} style={{border:'1px solid '+k.border,background:k.bg,color:k.text,borderRadius:8,minHeight:44,font:'inherit'}}> {save.isPending?'Saving…':'Save settings'}</button>
    {save.isError&&<p role="alert">Settings request failed. Reopen settings to verify the saved value.</p>}
    {save.isSuccess&&save.data.account_scope===scope&&<p role="status">Preferences saved. Scanner status reflects the refreshed run.</p>}
  </form>;
}
export function ApexBoard(){
  const qc=useQueryClient();
  const [settingsOpen,setSettingsOpen]=useState(false);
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
  const panel:React.CSSProperties={border:'1px solid '+k.border,borderRadius:10,padding:12,marginBottom:12,minWidth:0};
  const btn:React.CSSProperties={border:'1px solid '+k.border,borderRadius:8,padding:10,minHeight:44,background:k.bg,color:k.text,font:'inherit',fontWeight:600};
  const active=s?.phase==='RUNNING'&&s.market_phase==='continuous'&&s.capture?.connected===true;
  const signals=active?d?.signals??[]:[];
  const canStart=!!s&&s.market_phase==='continuous'&&!!s.account_scope&&(['READY','STOPPED','UNAVAILABLE'].includes(s.phase)||(s.phase==='BLOCKED'&&['EXISTING_APEX_CAPTURE','BROKER_MARKET_DATA_PERMISSION_REQUIRED'].includes(s.reason??'')))&&!pending;
  const canStop=!!s&&['RUNNING','STARTING'].includes(s.phase)&&!pending;
  // Durable emissions are the list; the current feed only enriches matching rows.
  const identity=(row:Signal)=>row.token+':'+row.timestamp_ms+':'+row.sequence;
  const entryIds=new Set(signals.map(identity));
  const liveById=new Map([...signals,...(active?d?.tracked_signals??[]:[])].map(row=>[identity(row),row]));
  const isToday=historyDate===today;
  const recordedRows=(saved?.signals??[]).map(row=>({...row,...(isToday?liveById.get(identity(row)):undefined)}));
  const recordedKeys=new Set(recordedRows.map(identity));
  // The server persists an emission before returning it as active. Show it
  // immediately on today's first page, without duplicating the history row.
  const recentRows=isToday&&historyOffset===0?Array.from(liveById.values()).filter(row=>!recordedKeys.has(identity(row))):[];
  const rows=[...recordedRows,...recentRows].sort((a,b)=>b.timestamp_ms-a.timestamp_ms||b.sequence-a.sequence);
  const renderSignal=(row:Signal)=>{
    const fresh=isToday&&liveById.has(identity(row));
    const value=(v:string|number|null|undefined)=>v==null?'—':v;
    const outcomes:Record<string,string>={OBSERVING:fresh?'Tracking':'Outcome unconfirmed',STOP_OBSERVED:'Stop observed',FINAL_TARGET_OBSERVED:'T4 observed',WINDOW_ENDED:'Observation ended',COVERAGE_INTERRUPTED:'Coverage interrupted'};
    const outcome=row.outcome_state?outcomes[row.outcome_state]??'Outcome unknown':'Outcome unknown';
    const entryOpen=fresh&&entryIds.has(identity(row));
    const pairedSpot=fresh&&row.spot_paired_quote_ms!=null&&row.spot_paired_quote_ms===row.last_quote_ms?row.spot_ltp:undefined;
    const targets=row.targets?.length?row.targets:[row.target];
    return <article key={row.signal_id??identity(row)} style={{borderBottom:'1px solid '+k.border,padding:'14px 0',minWidth:0}}>
      <div style={{display:'flex',justifyContent:'space-between',alignItems:'baseline',gap:8,flexWrap:'wrap'}}>
        <strong style={{fontSize:16}}>{row.underlying} · {value(row.strike)} {row.side}</strong>
        <span style={{color:k.dim}}>{stamp(row.timestamp_ms)} IST · {entryOpen?'Entry window':outcome}</span>
      </div>
      <div style={{color:k.dim,fontSize:12,overflowWrap:'anywhere'}}>{row.symbol} · Expiry {value(row.expiry)} · Lot {row.lot_size}</div>
      <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(88px,1fr))',gap:'12px 8px',marginTop:12}}>
        {([['Stock at signal',row.spot_at_signal],...(fresh?[['Paired stock',pairedSpot],['Option LTP',row.last_observed_option_ltp],['Observed bid',row.option_bid]]:[['Option at signal',row.option_ltp]]),['Entry',row.entry],['Stop loss',row.stop],...(row.exit_reference!=null?[['Observed exit bid',row.exit_reference]]:[])] as const).map(([label,v])=><div key={label}><div style={{color:k.dim,fontSize:11}}>{label}</div><strong style={{fontVariantNumeric:'tabular-nums'}}>{value(v)}</strong></div>)}
      </div>
      <div aria-label="Observed target progress" style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(68px,1fr))',gap:8,marginTop:12}}>
        {targets.map((target,index)=><div key={index} style={{padding:'6px 8px',border:'1px solid '+k.border,borderRadius:6,minWidth:0}}>
          <div style={{fontSize:11,color:k.dim}}>T{index+1}{row.target_reached!=null&&row.target_reached>=index+1?' · Hit':''}</div>
          <strong style={{fontVariantNumeric:'tabular-nums'}}>{target}</strong>
        </div>)}
      </div>
      <div style={{fontSize:11,color:k.dim,marginTop:6}}>{row.target_reached==null?'Target outcome unknown':row.target_reached===0?'No target observed yet':'Highest observed target: T'+row.target_reached} · Quote observations, not fills</div>
    </article>;
  };
  return <section aria-label="Sterling Apex real-time signals" style={{height:'100%',overflow:'auto',minWidth:0,padding:16,boxSizing:'border-box',color:k.text,background:k.bg,fontSize:13,lineHeight:1.5}}>
    <header style={{display:'flex',justifyContent:'space-between',flexWrap:'wrap',gap:8,alignItems:'center',marginBottom:12}}>
      <h2 style={{fontSize:19,margin:0}}>Apex signals</h2>
      <label><span style={{position:'absolute',width:1,height:1,overflow:'hidden',clipPath:'inset(50%)'}}>Signal history date</span><input aria-label="Signal history date" type="date" value={historyDate} max={s?.session_date} onChange={e=>setSelection({date:e.target.value,offset:0})} /></label>
    </header>
    {status.isError?<p role="alert">{forbidden(status.error)?'Sign in again to access signals.':'Signal service unavailable.'}</p>:reconnect?<div role="status" style={{display:'flex',alignItems:'center',gap:8,flexWrap:'wrap'}}><span>{reasons[s?.connection_reason??s?.reason??'']??'Market data connection required.'}</span><button type="button" style={btn} onClick={()=>requestLogin()}>Connect Zerodha</button></div>:s?.reason&&!active&&s.market_phase==='continuous'?<p role="alert">{reasons[s.reason]??'Scanner unavailable.'}</p>:null}
    <section aria-label="Generated signals">
      {!s?.account_scope?<p role="status" style={{color:k.dim}}>{status.isPending?'Loading signals…':'No signal account selected.'}</p>:history.isError?<><p role="alert">Recorded signals unavailable.</p>{recentRows.map(renderSignal)}</>:history.isPending?<>{recentRows.length?recentRows.map(renderSignal):<p role="status">Loading signals…</p>}</>:saved?<>
        {rows.length?<><div style={{color:k.dim,fontSize:12}}>{saved.total+recentRows.length} generated signal{saved.total+recentRows.length===1?'':'s'}</div>{rows.map(renderSignal)}</>:<div role="status" style={{textAlign:'center',padding:'48px 12px',color:k.dim}}><strong style={{color:k.text}}>No signals generated</strong><div>{isToday?(active?'Monitoring for qualifying opportunities.':s?.market_phase==='closed'?'Market closed.':'Live scanner not currently receiving verified quotes.'):'No recorded signals for this date.'}</div>{saved.coverage?.state!=='OBSERVED_FRAMES'&&<div>Market coverage is not established for this session.</div>}</div>}
        {(historyOffset>0||historyOffset+pageSize<saved.total)&&<div style={{display:'flex',gap:8,marginTop:12}}><button type="button" style={btn} disabled={!historyOffset} onClick={()=>setSelection({date:historyDate,offset:Math.max(0,historyOffset-pageSize)})}>Previous page</button><button type="button" style={btn} disabled={historyOffset+pageSize>=saved.total} onClick={()=>setSelection({date:historyDate,offset:historyOffset+pageSize})}>Next page</button></div>}
      </>:<p role="status">Signal history unavailable for this account.</p>}
    </section>
    <details style={{marginTop:16,color:k.dim}} onToggle={e=>setSettingsOpen(e.currentTarget.open)}>
      <summary style={{cursor:'pointer'}}>Strategy settings</summary>
      {settingsOpen&&(s?.account_scope?<ApexLotSettings key={s.account_scope} scope={s.account_scope} />:<p>Select a real market-data account.</p>)}
    </details>
    <details style={{marginTop:12,color:k.dim}}>
      <summary style={{cursor:'pointer'}}>Diagnostics</summary>
      <div style={{...panel,marginTop:8}}>
        <p>Scanner: {s?.phase?.replaceAll('_',' ')??'Unknown'} · Feed: {s?.capture?.connected?'Connected':'Not connected'}</p>
        <p>Market: {s?.market_phase??'Unknown'} · Session: {today||'—'}</p>
        <p>Active: {active?signals.length:'—'} · Generated today: {todayTotal??'—'}</p>
        <p>Stocks: {coverage?.stocks??d?.stocks??'—'} · Contracts: {coverage?.contracts??d?.contracts??'—'} · Frames: {coverage?.frames??d?.frames??'—'} · Rejected: {coverage?.rejected??d?.rejected??'—'}</p>
        <p>Fresh references: {s?.fresh_reference_stocks??'—'} / {s?.reference_stocks??'—'} · Eligible stocks: {s?.eligible_stocks??'—'} · Eligible contracts: {s?.eligible_contracts??'—'}</p>
        {(coverage?.diagnostics??d?.diagnostics)&&<dl style={{display:'grid',gridTemplateColumns:'1fr auto',gap:4}}>{Object.entries(coverage?.diagnostics??d?.diagnostics??{}).sort(([a],[b])=>a.localeCompare(b)).map(([key,count])=><React.Fragment key={key}><dt>{key.replaceAll('_',' ')}</dt><dd style={{margin:0}}>{count}</dd></React.Fragment>)}</dl>}
        {coverage?.last_reason&&<p>Last recorded reason: {reasons[coverage.last_reason]??coverage.last_reason}</p>}
        {s?.session_expires_at_ms!=null&&<p>Broker token window ends: {new Date(s.session_expires_at_ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST</p>}
        {action.isError&&<p role="alert">Scanner request failed.</p>}
        <div style={{display:'flex',gap:8,flexWrap:'wrap'}}>
          <button type="button" style={btn} disabled={!canStart} onClick={()=>mutate('start')}>Start scanner</button>
          <button type="button" style={btn} disabled={!canStop} onClick={()=>mutate('stop')}>Stop scanner</button>
          <button type="button" style={btn} onClick={()=>{action.reset();void status.refetch();if(s?.account_scope&&historyDate)void history.refetch();if(s?.account_scope&&today&&(historyDate!==today||historyOffset!==0))void currentHistory.refetch();}}>Refresh</button>
        </div>
        <p>Quote-derived signals, not orders or fills. Unknown prices and outcomes are shown as —. Historical coverage may be incomplete.</p>
      </div>
    </details>
  </section>;
}
