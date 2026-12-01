import React, {useState} from 'react';
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query';
import {api} from '../../../utils/api';
import {k} from '../../../styles/kiteUI';
import {useKiteStatusCardStore} from '../../../store/useKiteStatusCardStore';

type Signal = {signal_id?:string;symbol:string;token:number;underlying:string;side:'CE'|'PE';lot_size:number;entry:string;target:string;stop:string;velocity:string;spread:string;timestamp_ms:number;sequence:number};
type ScanData = {signals:Signal[];recent_signals:Signal[];generated:number;frames:number;rejected:number;contracts:number;stocks:number};
type ScanStatus = {connection_reason?:string|null;session_expires_at_ms?:number|null;reference_stocks?:number|null;fresh_reference_stocks?:number|null;account_scope:string|null;session_date:string;market_phase:string;phase:string;reason:string|null;capture:{connected?:boolean;token_count?:number;sequence?:number;dropped?:number}|null;data:ScanData|null;mode:'SIGNALS';live_execution:false};
type Coverage = {state:'OBSERVED_FRAMES'|'NO_OBSERVED_FRAMES';frames:number;rejected:number;stocks:number;contracts:number;attempts:number;last_phase:string;last_reason:string|null;last_updated_ms:number;complete_session:false};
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
export function ApexBoard(){
  const qc=useQueryClient();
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
  const renderSignal=(row:Signal)=><article key={row.signal_id??(row.token+':'+row.timestamp_ms+':'+row.sequence)} style={{...panel,marginBottom:8}}>
    <div style={{display:'flex',justifyContent:'space-between',gap:8,flexWrap:'wrap'}}><strong>{row.symbol}</strong><span>{row.side} · {row.lot_size} qty</span></div>
    <div style={{display:'grid',gridTemplateColumns:'repeat(3,minmax(0,1fr))',gap:8,marginTop:8}}>
      {[['Entry',row.entry],['Target',row.target],['Stop',row.stop]].map(([label,value])=><div key={label}><div style={{color:k.dim,fontSize:11}}>{label}</div><strong>{value}</strong></div>)}
    </div><p style={{color:k.dim,marginBottom:0}}>Observed {stamp(row.timestamp_ms)} IST · Velocity {Number(row.velocity).toFixed(2)} pts/s · Spread {row.spread}</p>
  </article>;
  return <section aria-label="Sterling Apex real-time signals" style={{height:'100%',overflow:'auto',minWidth:0,padding:12,boxSizing:'border-box',color:k.text,background:k.bg,fontSize:13,lineHeight:1.5}}>
    <header style={{display:'flex',justifyContent:'space-between',flexWrap:'wrap',gap:8,alignItems:'center'}}><h2 style={{fontSize:19,margin:0}}>Sterling Apex</h2><span style={{border:'1px solid '+k.border,borderRadius:20,padding:'4px 10px',fontWeight:600}}>LIVE SIGNALS</span></header>
    <p style={{color:k.dim}}>Stock-option momentum · 1-point target · minimum lot 1,000</p>
    <div style={panel}>
      <p role="status" style={{marginTop:0}}>Scanner: {status.isError?'Unavailable':s?.phase?.replaceAll('_',' ')??'Loading'} · Feed: {s?.capture?.connected?'Connected':s?.capture?'Disconnected':'Not active'}</p>
      <p>Market: {s?.market_phase?.replaceAll('_',' ')??'Unknown'} · Session: {s?.session_date??'—'}</p>
      {s?.reason&&<p role="alert">{reasons[s.reason]??s.reason.replaceAll('_',' ')}</p>}
      {s?.connection_reason&&s.connection_reason!==s.reason&&<p role="alert">{reasons[s.connection_reason]??s.connection_reason}</p>}
      {s?.session_expires_at_ms!=null&&<p>Broker token validity window ends: {new Date(s.session_expires_at_ms).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})} IST</p>}
      {reconnect&&<button type="button" style={{...btn,width:'100%',marginBottom:8}} onClick={()=>requestLogin()}>Connect Zerodha</button>}
      {status.isError&&<p role="alert">{forbidden(status.error)?'Sign in again to access your live signals.':'Signal scanner status is unavailable.'}</p>}
      {action.isError&&<p role="alert">Scanner request failed. Refresh before retrying.</p>}
      <div style={{display:'grid',gridTemplateColumns:'repeat(2,minmax(0,1fr))',gap:8}}>
        <button type="button" style={btn} disabled={!canStart} onClick={()=>mutate('start')}>Start scanner</button>
        <button type="button" style={btn} disabled={!canStop} onClick={()=>mutate('stop')}>Stop scanner</button>
        <button type="button" style={btn} onClick={()=>{action.reset();void status.refetch();if(s?.account_scope&&historyDate)void history.refetch();if(s?.account_scope&&today&&(historyDate!==today||historyOffset!==0))void currentHistory.refetch();}}>Refresh</button>
      </div>
    </div>
    <div style={{display:'grid',gridTemplateColumns:'repeat(2,minmax(0,1fr))',gap:8}}>
      {[['Active signals',active?signals.length:'—'],['Generated this session',todayTotal??'—'],['Stocks monitored',coverage?.stocks??d?.stocks??'—'],['Option contracts',coverage?.contracts??d?.contracts??'—'],['Observed frames',coverage?.frames??d?.frames??'—'],['Rejected observations',coverage?.rejected??d?.rejected??'—']].map(([label,value])=><div key={label} style={panel}><div style={{color:k.dim,fontSize:11}}>{label}</div><strong style={{fontSize:18}}>{value}</strong></div>)}
    </div>
    {currentSaved&&<p role="status">{coverage?.state==='OBSERVED_FRAMES'?'Observed quote coverage (not a complete-session guarantee).':coverage?.state==='NO_OBSERVED_FRAMES'?'No eligible quote frames recorded this session.':currentSaved.total>0?'Signals recorded; session coverage unknown.':'No coverage record for this session.'}{coverage?.last_reason?' Last recorded reason: '+(reasons[coverage.last_reason]??coverage.last_reason):''}</p>}
    {s?.reference_stocks!=null&&<p style={{color:k.dim}}>Fresh reference quotes: {s.fresh_reference_stocks??'—'} / {s.reference_stocks} eligible stocks.</p>}
    <section aria-label="Current live signals"><h3>Current signals</h3>{signals.length?signals.map(renderSignal):<p style={{color:k.dim}}>{active?'No qualifying fresh signals at this time.':s?.market_phase==='closed'?'Market closed. Review recorded signals below.':reconnect?'Live signals require a connected broker session.':'Waiting for the server scanner and fresh quotes.'}</p>}</section>
    <section aria-label="Recent signal history"><h3>Signal history</h3>
      <p style={{color:k.dim}}>Recorded signals only · Not current trade recommendations.</p>
      <div style={{display:'flex',flexWrap:'wrap',gap:8,alignItems:'center',marginBottom:8}}>
        <label>Session date <input aria-label="Signal history date" type="date" value={historyDate} max={s?.session_date} onChange={e=>setSelection({date:e.target.value,offset:0})} /></label>
        <button type="button" style={btn} onClick={()=>setSelection({date:'',offset:0})}>Today</button>
      </div>
      {!s?.account_scope?<p style={{color:k.dim}}>Select an account to access its signal history.</p>:history.isError?<p role="alert">Signal history unavailable. Refresh to retry.</p>:history.isPending?<p>Loading recorded signals…</p>:saved?<><p>{saved.total} recorded signal{saved.total===1?'':'s'} · {saved.session_date}</p>
        {saved.historical_replay==='NOT_AVAILABLE_WITHOUT_VERIFIED_QUOTE_FRAMES'&&<p style={{color:k.dim}}>Historical replay requires separately verified timestamped depth and stock quotes. Recorded emissions are not replayed signals.</p>}
        {saved.signals.length?saved.signals.map(renderSignal):<p style={{color:k.dim}}>No recorded signals for this date. {saved.coverage?.state==='OBSERVED_FRAMES'?'Quote frames were observed; full-session coverage is not guaranteed.':saved.coverage?.state==='NO_OBSERVED_FRAMES'?'No eligible quote frames were recorded.':'Historical coverage is unknown.'}</p>}
        <div style={{display:'flex',gap:8}}>
          <button type="button" style={btn} disabled={!historyOffset} onClick={()=>setSelection({date:historyDate,offset:Math.max(0,historyOffset-pageSize)})}>Previous page</button>
          <button type="button" style={btn} disabled={historyOffset+pageSize>=saved.total} onClick={()=>setSelection({date:historyDate,offset:historyOffset+pageSize})}>Next page</button>
        </div></>:<p style={{color:k.dim}}>Signal history is not available for the selected account.</p>}
    </section>
    <p style={{color:k.dim,fontSize:11}}>Quote-derived opportunities, not executed orders. Coverage is limited to discovered eligible contracts. History contains persisted signal emissions, not simulated or executed trades. Earlier unrecorded signals cannot be assumed to exist. Thresholds are uncalibrated; a one-point target is not a guaranteed outcome.</p>
  </section>;
}
