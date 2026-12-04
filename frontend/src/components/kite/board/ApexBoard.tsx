import React, {useState, useEffect} from 'react';
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query';
import {api} from '../../../utils/api';
import './ApexBoard.css';
import {ApexPaperResearch} from './ApexPaperResearch';
import {useUnsavedDraftGuard} from '../config/unsavedDraftGuard';
import {ConfigNote, PanelCard, PanelSectionHeading} from '../config/ConfigPrimitives';
import {useKiteStatusCardStore} from '../../../store/useKiteStatusCardStore';

type Signal = {session_date?:string;signal_id?:string;symbol:string;token:number;underlying:string;side:'CE'|'PE';lot_size:number;entry:string;target:string;stop:string;velocity:string;spread:string;timestamp_ms:number;sequence:number;strike?:string;expiry?:string;spot_at_signal?:string;option_bid?:string;option_ltp?:string|null;spot_ltp?:string;target_reached?:number;exit_reference?:string;targets?:string[];outcome_state?:string;last_observed_option_ltp?:string|null;last_quote_ms?:number;spot_paired_quote_ms?:number};
type DisplayQuote = {quote_ms:number;exchange_ms:number;ltp:string|null;bid?:string;ask?:string};
type ScanData = {display_options?:Record<string,DisplayQuote>;display_stocks?:Record<string,DisplayQuote>;signals:Signal[];tracked_signals?:Signal[];recent_signals:Signal[];generated:number;frames:number;rejected:number;contracts:number;stocks:number;diagnostics?:Record<string,number>};
type ScanStatus = {connection_reason?:string|null;session_expires_at_ms?:number|null;reference_stocks?:number|null;fresh_reference_stocks?:number|null;eligible_stocks?:number|null;eligible_contracts?:number|null;account_scope:string|null;session_date:string;market_phase:string;phase:string;reason:string|null;capture:{connected?:boolean;transport_connected?:boolean;token_count?:number;sequence?:number;dropped?:number}|null;data:ScanData|null;mode:'SIGNALS';live_execution:false};
type Coverage = {state:'OBSERVED_FRAMES'|'NO_OBSERVED_FRAMES';frames:number;rejected:number;stocks:number;contracts:number;attempts:number;last_phase:string;last_reason:string|null;last_updated_ms:number;complete_session:false;diagnostics?:Record<string,number>|null};
type SignalHistory = {range?:'PREVIOUS_FIVE';session_dates?:string[];calendar_state?:string;coverage?:Coverage|null;coverage_state?:string;historical_replay?:string;account_scope:string|null;session_date:string;state:'RECORDED'|'ACCOUNT_REQUIRED';signals:Signal[];total:number};
type HistorySession = {session_date:string;total:number;coverage_state:'OBSERVED_FRAMES'|'NO_OBSERVED_FRAMES'|'UNKNOWN'};
type HistoryCatalog = {account_scope:string|null;session_date:string;calendar_state:'VERIFIED'|'INCOMPLETE';state:'RECORDED'|'ACCOUNT_REQUIRED';sessions:HistorySession[]};
const recentDate='recent';
const dayLabel=(day:string)=>new Date(day+'T00:00:00Z').toLocaleDateString('en-GB',{day:'numeric',month:'short',timeZone:'UTC'});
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
  DISCOVERY_TIMEOUT:'Market-data discovery timed out. Automatic quote-only recovery is bounded.',
  NO_FRESH_REFERENCE_QUOTES:'No fresh underlying reference quotes. Check the market-data connection.',
  NO_ELIGIBLE_STOCK_OPTIONS:'No stock options met the universe and lot-size rules. Check the lot preference.',
  NO_FRESH_OPTION_FRAMES:'No fresh full option quotes for 90 seconds.',
  NO_VALID_OPTION_BOOKS:'No valid fresh full-lot option depth for 90 seconds.',
  NO_VALID_STOCK_QUOTES:'No valid fresh underlying quotes for 90 seconds.',
  BROKER_MARKET_DATA_REQUEST_REJECTED:'Broker rejected the market-data request. Verify configuration before restarting.',
  SCANNER_INTERNAL_ERROR:'Unexpected scanner fault. Review diagnostics before restarting.',
  SIGNAL_STORAGE_OR_IO_UNAVAILABLE:'Signal storage or market-data I/O is unavailable. Scanner stopped; retry after resolving the fault.',
  CAPTURE_CLEANUP_REQUIRED:'Market-data capture cleanup requires operator attention.',
  closed:'Market closed.',calendar_unknown:'Exchange calendar unavailable.',
};
const stamp=(ms:number)=>new Date(ms).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata',hour12:false});
const validPrice=(v:string|number|null|undefined):v is string|number=>v!=null&&String(v).trim()!==''&&Number.isFinite(Number(v))&&Number(v)>0;
const priceValue=(v:string|number|null|undefined)=>validPrice(v)?v:'—';
const expiryMonth=(expiry:string|undefined,sessionDate:string)=>{
  if(!expiry)return '—';
  if(!/^\d{4}-\d{2}-\d{2}$/.test(expiry))return expiry;
  const date=new Date(expiry+'T00:00:00Z');
  if(!Number.isFinite(date.getTime())||date.toISOString().slice(0,10)!==expiry)return expiry;
  const label=date.toLocaleDateString('en-GB',{month:'short',timeZone:'UTC'}).toUpperCase();
  return expiry.slice(0,4)===sessionDate.slice(0,4)?label:label+' '+expiry.slice(0,4);
};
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
const forbidden=(e:unknown)=>[401,403].includes((e as {status?:number}|null)?.status??0);
type LotPreferences={enabled:boolean;minimum:number};
type SettingsResponse={account_scope:string|null;preferences:LotPreferences|null;effective:LotPreferences|null};
function ApexLotSettings({scope,guardDraft=false}:{scope:string;guardDraft?:boolean}){
  const qc=useQueryClient();
  const settings=useQuery({queryKey:['apex-signal-settings',scope],queryFn:({signal})=>api.get<SettingsResponse>(base+'/settings',{signal}),retry:false,gcTime:0,refetchOnMount:'always'});
  const prefs=settings.isSuccess&&!settings.isError&&settings.data.account_scope===scope?settings.data.preferences:null;
  const [enabled,setEnabled]=useState(false);
  const [minimum,setMinimum]=useState('');
  useEffect(()=>{if(prefs){setEnabled(prefs.enabled);setMinimum(String(prefs.minimum));}},[prefs?.enabled,prefs?.minimum]);
  const save=useMutation({mutationFn:()=>api.post<SettingsResponse>(base+'/settings',{account_scope:scope,enabled,minimum:enabled?Number(minimum):prefs?.minimum??1000}),onSuccess:()=>{void qc.invalidateQueries({queryKey:['apex-signal-settings',scope]});void qc.invalidateQueries({queryKey:['apex-live-signals']});}});
  const valid=/^[0-9]+$/.test(minimum)&&Number.isSafeInteger(Number(minimum))&&Number(minimum)>=1&&Number(minimum)<=2147483647;
  const dirty=!!prefs&&(enabled!==prefs.enabled||(enabled&&Number(minimum)!==prefs.minimum));
  const draftId=React.useId();
  useUnsavedDraftGuard(draftId,guardDraft&&dirty);
  if(!prefs)return <p role="status">{settings.isError?'Settings unavailable.':settings.isSuccess?'Settings unavailable for the selected account.':'Loading strategy settings…'} <button type="button" onClick={()=>void settings.refetch()}>Retry</button></p>;
  return <form onSubmit={e=>{e.preventDefault();if((valid||!enabled)&&dirty&&!save.isPending)save.mutate();}} className="apx-settings">
    <label className="apx-check"><input type="checkbox" checked={enabled} disabled={save.isPending} onChange={e=>{save.reset();setEnabled(e.target.checked);}} />Enable minimum lot quantity</label>
    <label>Minimum units per exchange lot <input type="number" inputMode="numeric" min={1} max={2147483647} step={1} value={minimum} disabled={!enabled||save.isPending} onChange={e=>{save.reset();setMinimum(e.target.value);}} /></label>
    <small className="apx-muted">Off scans eligible stock options regardless of lot size. The exchange lot size is unchanged. Saving an active scanner preference refreshes its quote subscription.</small>
    <button type="submit" disabled={(!valid&&enabled)||!dirty||save.isPending} className="apx-primary"> {save.isPending?'Saving…':'Save settings'}</button>
    {save.isError&&<p role="alert">Settings request failed. Reopen settings to verify the saved value.</p>}
    {save.isSuccess&&save.data.account_scope===scope&&<p role="status">Preferences saved. Scanner status reflects the refreshed run.</p>}
  </form>;
}
// Reuse the board's account-scoped settings and scanner query; no separate preference store.
export function ApexSettingsPanel(){
  const qc=useQueryClient();
  const requestLogin=useKiteStatusCardStore(state=>state.requestLogin);
  const status=useQuery({queryKey:['apex-live-signals'],queryFn:({signal})=>api.get<ScanStatus>(base+'/status',{signal}),refetchInterval:q=>forbidden(q.state.error)?false:2000,retry:false,gcTime:0,refetchOnMount:'always'});
  const action=useMutation({mutationFn:(verb:'start'|'stop')=>api.post<ScanStatus>(base+'/'+verb,{}),onSettled:()=>{void qc.invalidateQueries({queryKey:['apex-live-signals']});}});
  const s=status.isSuccess&&status.isFetchedAfterMount&&!status.isError?status.data:undefined;
  const realScope=s?.account_scope&&!['NO_ACTIVE_ACCOUNT','REAL_MARKET_DATA_REQUIRED'].includes(s.connection_reason??'')?s.account_scope:null;
  const canStart=!!s&&!!realScope&&s.market_phase==='continuous'&&(['READY','STOPPED','UNAVAILABLE'].includes(s.phase)||(s.phase==='BLOCKED'&&['EXISTING_APEX_CAPTURE','BROKER_MARKET_DATA_PERMISSION_REQUIRED'].includes(s.reason??'')))&&!action.isPending;
  // A paper run needs a durable pause even when the scanner never started
  // or discovery failed. Do not require a running scanner just to pause it.
  const canStop=!!s&&!!realScope&&s.market_phase==='continuous'&&
    s.reason!=='PAUSED_FOR_SESSION'&&s.reason!=='ACCOUNT_TRANSITION'&&
    !s.connection_reason&&
    (['RUNNING','STARTING','READY','STOPPED','UNAVAILABLE'].includes(s.phase)||
      (s.phase==='BLOCKED'&&s.reason==='EXISTING_APEX_CAPTURE'))&&!action.isPending;
  const reconnect=!!s&&[s.reason,s.connection_reason].some(reason=>['NO_ACTIVE_ACCOUNT','REAL_MARKET_DATA_REQUIRED','BROKER_CREDENTIALS_REQUIRED','BROKER_LOGIN_REQUIRED','BROKER_SESSION_EXPIRED_OR_UNKNOWN','BROKER_SESSION_REJECTED','CONNECT_MARKET_DATA_ACCOUNT'].includes(reason??''));
  const content:React.CSSProperties={padding:'0 18px 16px',display:'grid',gap:10,minWidth:0};
  return <section className="apex-board" aria-label="Apex engine settings">
    <PanelCard>
      <PanelSectionHeading title="Scanner" description="Quote-only signals. No live execution." />
      <div style={content}>
        <p role="status">Scanner: {s?.phase?.replaceAll('_',' ')??'Unknown'} · Feed: {s?.capture?.connected?'Connected':s?.capture?.transport_connected?'Synchronizing':'Not connected'} · Market: {s?.market_phase??'Unknown'}</p>
        {status.isError&&<p role="alert">{forbidden(status.error)?'Sign in again to access Apex.':'Scanner status unavailable.'}</p>}
        {s?.reason&&<p>{reasons[s.reason]??s.reason}</p>}
        {action.isError&&<p role="alert">Scanner request failed. Refresh status before retrying.</p>}
        <div style={{display:'flex',gap:8,flexWrap:'wrap'}}>
          <button type="button" disabled={!canStart} onClick={()=>action.mutate('start')}>Start scanner</button>
          <button type="button" disabled={!canStop} onClick={()=>action.mutate('stop')}>Pause scanner for session</button>
          <button type="button" onClick={()=>{action.reset();void status.refetch();}}>Refresh status</button>
          {reconnect&&<button type="button" onClick={()=>requestLogin()}>Connect Zerodha</button>}
        </div>
      </div>
    </PanelCard>
    <PanelCard>
      <PanelSectionHeading title="Opportunity selection" description="Preferences apply to the selected real market-data account." />
      <div style={content}>
        {realScope?<ApexLotSettings key={realScope} scope={realScope} guardDraft/>:<p>{status.isPending?'Loading account…':'Select a real market-data account to edit preferences.'}</p>}
      </div>
    </PanelCard>
    <PanelCard>
      <PanelSectionHeading title="Strategy baseline" description="Read-only quote-observation rules, not profitability guarantees." />
      <div style={content}>
        <dl style={{display:'grid',gridTemplateColumns:'minmax(0,1fr) minmax(0,1fr)',gap:8,margin:0}}>
          {[
            ['Universe','Stock options; nearest strike per side; cap 512 tokens'],
            ['Minimum premium velocity','0.50 points/s'],
            ['Minimum directional stock return','0.01%'],
            ['Full-lot book friction cap','0.50 points'],
            ['Quote freshness / exchange age / gap','5 seconds each'],
            ['Entry window','15 seconds'],
            ['Initial stop distance','1 point'],
            ['Target distances','1 / 2 / 3 / 4 points'],
            ['Trailing reference','1 point after T1; capped at T4'],
            ['Outcome observation horizon','15 minutes']
          ].map(([label,value])=><React.Fragment key={label}><dt>{label}</dt><dd style={{margin:0,overflowWrap:'anywhere'}}>{value}</dd></React.Fragment>)}
        </dl>
        <ConfigNote>These are uncalibrated release parameters, not editable trading settings. Targets and stops are observed quote references.</ConfigNote>
      </div>
    </PanelCard>
    <PanelCard>
      <PanelSectionHeading title="Diagnostics" description="Unavailable observations are not treated as zero." />
      <div style={content}>
        <p>Stocks: {s?.data?.stocks??'—'} · Contracts: {s?.data?.contracts??'—'} · Frames: {s?.data?.frames??'—'} · Rejected: {s?.data?.rejected??'—'} · Generated: {s?.data?.generated??'—'}</p>
        {s?.data?.diagnostics&&<dl style={{display:'grid',gridTemplateColumns:'minmax(0,1fr) auto',gap:6}}>{Object.entries(s.data.diagnostics).sort(([a],[b])=>a.localeCompare(b)).map(([key,value])=><React.Fragment key={key}><dt style={{overflowWrap:'anywhere'}}>{key.replaceAll('_',' ')}</dt><dd style={{margin:0}}>{value}</dd></React.Fragment>)}</dl>}
        <ConfigNote>Signals and observed target/stop references do not establish executable fills or guaranteed profit.</ConfigNote>
      </div>
    </PanelCard>
    {realScope&&<ApexPaperResearch key={realScope} scope={realScope} scannerPaused={s?.phase==='STOPPED'&&s?.reason==='PAUSED_FOR_SESSION'}/>}
  </section>;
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
  // Stored history has its own authenticated read path. A transient scanner
  // failure is not evidence that previously recorded signals disappeared.
  const catalogQuery=useQuery({queryKey:['apex-history-sessions',s?.account_scope],queryFn:({signal})=>api.get<HistoryCatalog>(base+'/history/sessions',{signal}),enabled:!forbidden(status.error),retry:false,gcTime:0,refetchOnMount:'always',refetchInterval:q=>forbidden(q.state.error)?false:10000});
  const catalog=catalogQuery.isSuccess&&catalogQuery.isFetchedAfterMount&&!catalogQuery.isError&&Array.isArray(catalogQuery.data.sessions)?catalogQuery.data:undefined;
  const accessDenied=forbidden(status.error)||forbidden(catalogQuery.error);
  // Never join rows from a different account when the selection changes.
  // A legacy server without the catalog can still serve the original date API.
  const historyScope=accessDenied?null:catalog?(s&&catalog.account_scope!==s.account_scope?null:catalog.account_scope):s?.account_scope??null;
  useEffect(()=>setSelection(prev=>prev.offset===0?prev:{...prev,offset:0}),[historyScope]);
  const availableSessions=historyScope&&catalog&&catalog.account_scope===historyScope?catalog.sessions:[];
  const today=s?.session_date||catalog?.session_date||'';
  const historyDate=selection.date||today;
  const historyOffset=selection.offset;
  const isRecent=historyDate===recentDate;
  const isToday=!isRecent&&historyDate===today;
  const history=useQuery({queryKey:['apex-signal-history',historyScope,historyDate,historyOffset,isRecent?today:''],queryFn:({signal})=>api.get<SignalHistory>(base+(isRecent?'/history/recent?':'/history?session_date='+encodeURIComponent(historyDate)+'&')+'limit='+pageSize+'&offset='+historyOffset,{signal}),enabled:!!historyScope&&!!historyDate&&(!isRecent||!!today),retry:false,gcTime:0,refetchOnMount:'always',refetchInterval:q=>forbidden(q.state.error)||!isToday||historyOffset>0?false:5000});
  // Today's durable total remains independent of the selected historical page.
  const currentHistory=useQuery({queryKey:['apex-signal-history',historyScope,today,0,''],queryFn:({signal})=>api.get<SignalHistory>(base+'/history?session_date='+encodeURIComponent(today)+'&limit='+pageSize+'&offset=0',{signal}),enabled:!!historyScope&&!!today,retry:false,gcTime:0,refetchOnMount:'always',refetchInterval:q=>forbidden(q.state.error)?false:5000});
  const currentSaved=currentHistory.isSuccess&&!currentHistory.isError&&!!historyScope&&currentHistory.data.account_scope===historyScope&&currentHistory.data.session_date===today&&currentHistory.data.state==='RECORDED'?currentHistory.data:undefined;
  const todayTotal=currentSaved?.total??availableSessions.find(row=>row.session_date===today)?.total;
  const coverage=currentSaved?.coverage;
  const reconnect=!!s&&[s.reason,s.connection_reason].some(reason=>['NO_ACTIVE_ACCOUNT','REAL_MARKET_DATA_REQUIRED','BROKER_CREDENTIALS_REQUIRED','BROKER_LOGIN_REQUIRED','BROKER_SESSION_EXPIRED_OR_UNKNOWN','BROKER_SESSION_REJECTED','CONNECT_MARKET_DATA_ACCOUNT'].includes(reason??''));
  const saved=history.isSuccess&&!history.isError&&!!historyScope&&history.data.account_scope===historyScope&&history.data.session_date===(isRecent?today:historyDate)&&history.data.state==='RECORDED'&&(!isRecent||history.data.range==='PREVIOUS_FIVE')?history.data:undefined;
  const pending=action.isPending;
  const mutate=action.mutate;
  const d=s?.data;
  const active=!accessDenied&&!!historyScope&&!!s&&s.account_scope===historyScope&&s.phase==='RUNNING'&&s.market_phase==='continuous'&&s.capture?.connected===true;
  const signals=active?d?.signals??[]:[];
  const canStart=!!s&&s.market_phase==='continuous'&&!!s.account_scope&&(['READY','STOPPED','UNAVAILABLE'].includes(s.phase)||(s.phase==='BLOCKED'&&['EXISTING_APEX_CAPTURE','BROKER_MARKET_DATA_PERMISSION_REQUIRED'].includes(s.reason??'')))&&!pending;
  const canStop=!!s&&['RUNNING','STARTING'].includes(s.phase)&&!pending;
  // Durable emissions are the list; the current feed only enriches matching rows.
  const identity=(row:Signal)=>row.token+':'+row.timestamp_ms+':'+row.sequence;
  const entryIds=new Set(signals.map(identity));
  const liveById=new Map([...signals,...(active?d?.tracked_signals??[]:[])].map(row=>[identity(row),row]));
  const recordedById=new Map((saved?.signals??[]).map(row=>[identity(row),row]));
  const trackedById=new Map((active?d?.tracked_signals??[]:[]).map(row=>[identity(row),row]));
  const recordedRows=(saved?.signals??[]).map(row=>({...row,...(isToday?liveById.get(identity(row)):undefined),spot_at_signal:row.spot_at_signal,option_ltp:row.option_ltp}));
  const recordedKeys=new Set(recordedRows.map(identity));
  // The server persists an emission before returning it as active. Show it
  // immediately on today's first page, without duplicating the history row.
  const newestFirst=(a:Signal,b:Signal)=>(isRecent?(b.session_date??'').localeCompare(a.session_date??''):0)||b.timestamp_ms-a.timestamp_ms||(a.signal_id&&b.signal_id?(a.signal_id<b.signal_id?1:a.signal_id>b.signal_id?-1:0):b.sequence-a.sequence);
  const lastRecorded=saved?.signals[saved.signals.length-1];
  // The active/tracked feed can contain an older emission outside this page.
  // The durable API sorts by timestamp and signal ID, so use that same boundary.
  const recentRows=isToday&&historyOffset===0?Array.from(liveById.values()).filter(row=>!recordedKeys.has(identity(row))&&(!saved||saved.signals.length<pageSize||!lastRecorded||newestFirst(row,lastRecorded)<0)):[];
  const rows=[...recordedRows,...recentRows].sort(newestFirst).slice(0,pageSize);
  const query=search.trim().toLocaleLowerCase('en-IN');
  const matches=(row:Signal)=>(sideFilter==='ALL'||row.side===sideFilter)&&(!entryOnly||!isToday||entryIds.has(identity(row)))&&(!query||[row.symbol,row.underlying,row.strike??'',row.expiry??''].some(value=>String(value).toLocaleLowerCase('en-IN').includes(query)));
  const filteredRows=rows.filter(matches);
  const filteredRecent=recentRows.filter(matches);
  const filtering=!!query||sideFilter!=='ALL'||(entryOnly&&isToday);
  const clearFilters=()=>{setSearch('');setSideFilter('ALL');setEntryOnly(false);};
  const selectDate=(date:string)=>{clearFilters();setSelection({date,offset:0});};
  const pastSessions=availableSessions.filter(day=>day.session_date!==today);
  const historyLabel=isRecent?'Recorded signals · Last 5 trading days':isToday?'Session signals':dayLabel(historyDate)+' signals';
  const filterEmpty=<div className="apx-empty" role="status"><strong>No matching signals on this page</strong><span>Adjust the filters or check another history page.</span></div>;
  const renderSignal=(row:Signal)=>{
    const fresh=isToday&&liveById.has(identity(row));
    const value=(v:string|number|null|undefined)=>v==null?'—':v;
    const outcomes:Record<string,string>={OBSERVING:fresh?'':'Outcome unconfirmed',STOP_OBSERVED:'Stop observed',FINAL_TARGET_OBSERVED:'T4 observed',WINDOW_ENDED:'Observation ended',COVERAGE_INTERRUPTED:'Coverage interrupted'};
    const outcome=row.outcome_state?outcomes[row.outcome_state]??'Outcome unknown':'Outcome unknown';
    const entryOpen=fresh&&entryIds.has(identity(row));
    const live=fresh?liveById.get(identity(row)):undefined;
    const original=recordedById.get(identity(row))??(isToday?trackedById.get(identity(row)):undefined);
    const initialOption=original?.option_ltp??(row.last_quote_ms===row.timestamp_ms?row.option_ltp:undefined);
    const pairedSpot=live&&live.spot_paired_quote_ms!=null&&live.spot_paired_quote_ms===live.last_quote_ms?live.spot_ltp:undefined;
    const displayOption=isToday&&active?d?.display_options?.[String(row.token)]:undefined;
    const displayStock=isToday&&active?d?.display_stocks?.[row.underlying]:undefined;
    // On a server with the display cache, absence means no fresh quote.
    // Fall back to tracking fields only for older API versions.
    const liveOption=d?.display_options!==undefined?displayOption?.ltp:live?.last_observed_option_ltp;
    const currentStock=d?.display_stocks!==undefined?displayStock?.ltp:pairedSpot;
    const currentBid=d?.display_options!==undefined?displayOption?.bid:live?.option_bid;
    const stockMove=priceMove(row.spot_at_signal,currentStock);
    const optionMove=priceMove(initialOption,liveOption);
    // Preserve recorded evidence when live tracking ends; do not label it live.
    const recordedOption=recordedById.get(identity(row))?.last_observed_option_ltp;
    const lastOption=validPrice(recordedOption)?recordedOption:!isToday&&validPrice(row.last_observed_option_ltp)?row.last_observed_option_ltp:undefined;
    const hasLiveOption=isToday&&validPrice(liveOption);
    const hasLiveSpot=isToday&&validPrice(currentStock);
    const hasLiveBid=isToday&&!hasLiveOption&&validPrice(currentBid);
    const lastBid=recordedById.get(identity(row))?.option_bid;
    const hasRecordedBid=!hasLiveOption&&!hasLiveBid&&!validPrice(lastOption)&&!validPrice(initialOption)&&validPrice(lastBid);
    const displayedOption=hasLiveOption?liveOption:hasLiveBid?currentBid:validPrice(lastOption)?lastOption:hasRecordedBid?lastBid:initialOption;
    const displayedSpot=hasLiveSpot?currentStock:row.spot_at_signal;
    const optionLabel=hasLiveOption?'Option LTP':hasLiveBid?'Option bid':validPrice(lastOption)?'Last recorded LTP':hasRecordedBid?'Last recorded bid':'Signal LTP';
    const stockLabel=hasLiveSpot?'Stock LTP':'Stock at signal';
    const entryMove=priceMove(row.entry,displayedOption);
    const quoteTime=displayOption?.quote_ms??live?.last_quote_ms;
    const validQuoteTime=quoteTime!=null&&Number.isFinite(quoteTime);
    const targets=row.targets?.length?row.targets:[row.target];
    const quoteState=!live&&!displayOption&&!displayStock?'unavailable':(!hasLiveOption&&!hasLiveBid)||!hasLiveSpot||!validQuoteTime?'partial':'observed';
    const tone=entryOpen?'good':row.outcome_state==='STOP_OBSERVED'?'danger':row.outcome_state==='COVERAGE_INTERRUPTED'?'warn':'neutral';
    return <article key={row.signal_id??identity(row)} className="apx-card" aria-label={row.symbol} data-entry-window={entryOpen}>
      <div className="apx-card-top">
        <div className="apx-contract apx-contract-title">
          <strong>{row.underlying} <span title={row.expiry?'Expiry '+row.expiry:undefined}>{expiryMonth(row.expiry,row.session_date??historyDate)}</span> {value(row.strike)} <span className="apx-side" data-side={row.side}>{row.side}</span></strong>
        </div>
        <div className="apx-card-status">
          <time className="apx-signal-time" aria-label="Signal generated at" dateTime={Number.isFinite(row.timestamp_ms)?new Date(row.timestamp_ms).toISOString():undefined}>{Number.isFinite(row.timestamp_ms)?(isRecent&&row.session_date?dayLabel(row.session_date)+' · ':'')+stamp(row.timestamp_ms)+' IST':'—'}</time>
        </div>
      </div>
      <div className="apx-price-board" aria-label={isToday?"Entry and current prices":"Entry and historical prices"}>
        <dl className="apx-option-hero">
          <div className="apx-entry-anchor" data-kind="entry"><dt>Entry</dt><dd>{value(row.entry)}</dd></div>
          <div className="apx-hero-primary"><dt>{optionLabel}</dt><dd className="apx-current-value" data-price-kind="option"><span>{priceValue(displayedOption)}</span><span className="apx-entry-delta" data-tone={entryMove?.tone??'flat'} aria-label="Option points from entry">{entryMove?entryMove.points+' pts':'— pts'} <span>from entry</span></span></dd></div>
          <div className="apx-stock-ltp"><dt>{stockLabel}</dt><dd>{priceValue(displayedSpot)}</dd></div>
        </dl>
      </div>
      <details className="apx-signal-details">
        <summary><span className="apx-summary-state">{quoteState!=='observed'&&<span className="apx-quote-note" data-quote-state={quoteState}>{quoteState==='unavailable'?(isToday?'Live quote unavailable':'Recorded history'):[!hasLiveOption&&!hasLiveBid?'Option quote unavailable':'',!hasLiveSpot?'Stock quote not paired':'',!validQuoteTime?'Quote time unavailable':''].filter(Boolean).join(' · ')}</span>}{(entryOpen||outcome)&&<span className="apx-status" data-tone={tone}>{entryOpen?'Entry window':outcome}</span>}</span><span className="apx-details-label">Details<span aria-hidden="true" className="apx-disclosure-chevron"/></span></summary>
        <div className="apx-expanded-content">
          {!live&&row.last_observed_option_ltp!=null&&<p className="apx-quote-note">Last recorded option LTP: {row.last_observed_option_ltp}</p>}
          {displayOption&&validQuoteTime&&<p className="apx-quote-note">Option quote observed: {stamp(quoteTime!)} IST · Display only; does not reopen an entry.</p>}
          {displayStock&&<p className="apx-quote-note">Stock quote observed: {stamp(displayStock.quote_ms)} IST</p>}
      <div className="apx-target-line">
        <div className="apx-level-legend"><div role="group" aria-label="Stop and observed target levels" className="apx-targets" style={{gridTemplateColumns:`repeat(${targets.length+1},minmax(0,1fr))`}}>
          <div className="apx-target apx-stop-level"><span className="apx-target-label" aria-label="Stop loss">SL</span><strong>{value(row.stop)}</strong></div>
          {targets.map((target,index)=>{
            const hit=row.target_reached!=null&&row.target_reached>=index+1;
            return <div key={index} className="apx-target" data-hit={hit} data-observation={row.target_reached==null?'unknown':hit?'hit':'not-observed'}><span className="apx-target-label">T{index+1}{hit?' ✓':row.target_reached==null?' ?':''}</span><strong>{target}</strong></div>;
          })}
        </div>
        </div>
        {row.target_reached==null&&<span className="apx-sr-only">Target outcome unknown</span>}
      </div>
      <dl className="apx-fields"><div className="apx-field"><dt>Contract</dt><dd>{row.symbol}</dd></div><div className="apx-field"><dt>Expiry</dt><dd>{value(row.expiry)}</dd></div><div className="apx-field"><dt>Stock price at signal</dt><dd>{priceValue(row.spot_at_signal)}</dd></div><div className="apx-field"><dt>Lot quantity</dt><dd>{value(row.lot_size)}</dd></div><div className="apx-field"><dt>Option price at signal</dt><dd>{value(initialOption)}</dd></div>{row.exit_reference!=null&&<div className="apx-field"><dt>Observed exit bid</dt><dd>{value(row.exit_reference)}</dd></div>}<div className="apx-field"><dt>Option change from signal LTP</dt><dd className="apx-price-move" data-tone={optionMove?.tone??'flat'}>{optionMove?optionMove.text+' vs signal LTP':'—'}</dd></div><div className="apx-field"><dt>Stock change from signal price</dt><dd className="apx-price-move" data-tone={stockMove?.tone??'flat'}>{stockMove?stockMove.text+' vs signal stock price':'—'}</dd></div><div className="apx-field"><dt>Velocity at signal (points/s)</dt><dd>{value(row.velocity)}</dd></div></dl></div></details>

    </article>;
  };
  const statusLabel=status.isError?'Service unavailable':!s?'Checking connection':active?'Scanner active':s.market_phase==='closed'?'Market closed':s.phase?.replaceAll('_',' ')??'Unknown';
  const statusTone=active?'good':status.isError||reconnect||s?.phase==='BLOCKED'||s?.phase==='UNAVAILABLE'||s?.phase==='RUNNING'?'warn':'neutral';
  const refresh=()=>{action.reset();void status.refetch();void catalogQuery.refetch();if(historyScope&&historyDate)void history.refetch();if(historyScope&&today&&(!isToday||historyOffset!==0))void currentHistory.refetch();};
  const count=saved?Math.max(saved.total+recentRows.length,isToday&&historyOffset===0?rows.length:0):undefined;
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
      {status.isError?<p className="apx-notice" role="alert">{forbidden(status.error)?'Sign in again to access signals.':'Live scanner status unavailable. Recorded history can still be read.'}</p>:reconnect?<div role="status" className="apx-notice"><span>{reasons[s?.connection_reason??s?.reason??'']??'Market data connection required.'}</span><button type="button" className="apx-primary" onClick={()=>requestLogin()}>Connect Zerodha</button></div>:s?.reason&&!active&&s.market_phase==='continuous'?<p className="apx-notice" role="alert">{reasons[s.reason]??'Scanner unavailable.'}</p>:null}
      <section aria-label="Generated signals" className="apx-section-content">
        <div className="apx-section-head">
          <div>
            <h3>{historyDate?historyLabel:'Signal history'}</h3>
            {count!=null&&count>0&&<p className="apx-muted">{count} generated signal{count===1?'':'s'}</p>}
          </div>
          <div className="apx-toolbar">
            <label className="apx-date">History date<input aria-label="Signal history date" type="date" value={isRecent?'':historyDate} max={today||undefined} onChange={e=>selectDate(e.target.value)} /></label>
            <button type="button" disabled={isToday&&historyOffset===0||!today} onClick={()=>selectDate('')}>Today</button>
          </div>
        </div>
        {historyScope&&<div className="apx-history-nav" aria-label="Recent trading sessions">
          <button type="button" className="apx-history-all" aria-pressed={isRecent} onClick={()=>selectDate(recentDate)}>Last 5 trading days{pastSessions.length>0&&<span> · {pastSessions.reduce((total,day)=>total+day.total,0)} recorded</span>}</button>
          {pastSessions.length>0&&<div className="apx-history-dates" role="group" aria-label="Previous trading dates">{pastSessions.map(day=><button type="button" key={day.session_date} aria-pressed={historyDate===day.session_date} aria-label={day.session_date+' · '+day.total+' recorded signals · '+(day.coverage_state==='OBSERVED_FRAMES'?'quotes observed':day.coverage_state==='NO_OBSERVED_FRAMES'?'no observed quotes':'coverage unknown')} onClick={()=>selectDate(day.session_date)}><span>{dayLabel(day.session_date)}</span><strong>{day.total}</strong><span className="apx-history-coverage" data-coverage={day.coverage_state}>{day.coverage_state==='OBSERVED_FRAMES'?'Observed':day.coverage_state==='NO_OBSERVED_FRAMES'?'No quotes':'Unknown'}</span></button>)}</div>}
          {catalog?.calendar_state==='INCOMPLETE'&&<p className="apx-muted">Verified calendar incomplete. Use the date picker for other recorded sessions.</p>}
          {catalogQuery.isError&&<p className="apx-muted">Session list unavailable. You can still select a history date.</p>}
        </div>}
        {!!historyScope&&<div className="apx-filter-panel">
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
        {!historyScope?<div className="apx-empty" role="status">{accessDenied?'Sign in again to access recorded signals.':status.isPending||catalogQuery.isPending?'Loading signals…':catalogQuery.isError?'Recorded history unavailable.':'No signal account selected.'}</div>:history.isError?<><p className="apx-notice" role="alert">Recorded signals unavailable.</p><div className="apx-list">{filteredRecent.map(renderSignal)}</div></>:history.isPending?<>{recentRows.length?(filteredRecent.length?<div className="apx-list">{filteredRecent.map(renderSignal)}</div>:filterEmpty):<p className="apx-empty" role="status">Loading signals…</p>}</>:saved?<>
          {rows.length?(filteredRows.length?<div className="apx-list">{filteredRows.map(renderSignal)}</div>:filterEmpty):<div role="status" className="apx-empty">
            <span className="apx-empty-icon" aria-hidden="true"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><path d="M12 12l6-6"/></svg></span>
            <strong>{isToday?'No signals generated':'No recorded signals'}</strong><div>{isToday?(active?'Monitoring for qualifying opportunities.':s?.market_phase==='closed'?'Market closed.':'Live scanner not currently receiving verified quotes.'):isRecent?'No recorded signals in the available previous trading sessions.':'No recorded signals for this date.'}</div>{isRecent?<div>Review the daily counts and coverage above. Missing records do not establish a completed scan.</div>:saved.coverage?.state!=='OBSERVED_FRAMES'&&<div>Market coverage is not established for this session.</div>}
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
        <p>Scanner: {s?.phase?.replaceAll('_',' ')??'Unknown'} · Feed: {s?.capture?.connected?'Connected':s?.capture?.transport_connected?'Synchronizing':'Not connected'}</p>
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
          <button type="button" onClick={refresh} disabled={status.isFetching||history.isFetching||currentHistory.isFetching||catalogQuery.isFetching}>{status.isFetching||history.isFetching||currentHistory.isFetching||catalogQuery.isFetching?'Refreshing…':'Refresh'}</button>
        </div>
        <p className="apx-mode-note">Quote-derived signals, not orders or fills. Unknown prices and outcomes are shown as —. Historical coverage may be incomplete.</p>
      </div>
    </details>
  </section>;
}
