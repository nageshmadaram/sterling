import {useState} from 'react';
import {useQueries} from '@tanstack/react-query';
import {useKiteAccounts} from '../../../hooks/useKite';
import {useIsSimulation} from '../../../store/useViewStore';
import {api} from '../../../utils/api';
import './ApexBoard.css';

const MARKETS=['NIFTY','SENSEX','BANKNIFTY'] as const;
type Market=typeof MARKETS[number];
type Signal={
  id:string; symbol:string; token:number; side:'CE'|'PE'; strike:number; expiry:string;
  underlying:Market; timestamp_ms:number; entry:number; stop:number; target:number;
  last_closed_price:number|null; spot_at_signal:number; range:string; range_low:number;
  range_high:number; model:string; divergence:string; index_structure:string;
  ce_structure:string; pe_structure:string; smt_points:number; smt_minimum:number;
  smt_upper:number; threshold_status:string; model_one_level:number;
  purge_minute:number; confirmation_minute:number; q4:boolean; outcome:string;
  alternate_references:string[]; author_verified:false; live_execution:false;
  variant?:string; reference_session_date?:string; prior_reference?:boolean;
  gift_structure?:{kind:string;gap:number;model_one:boolean}|null;
  smt_aligned_points?:number; smt_range_gap?:number; smt_anchor_minute?:number;
  model_one_pairs?:{primary:boolean;opposite:boolean;index:boolean}; invalidation_pct?:number;
  model_one_closes?:{primary:number|null;opposite:number|null;index:number|null};
  sweep_minute?:number; later_purge_reference?:boolean; symmetric_pe_reference?:boolean; expiry_day?:boolean;
  manipulation_minute?:number|null; classical_research?:boolean;
  entry_geometry?:{purge_open:number;purge_high:number;purge_low:number;purge_close:number;primary_confirmation_close:number;primary_confirmation_open:number;primary_confirmation_high:number;primary_confirmation_low:number;selection:string;reference_policy:string;intrabar_order:string};
  management?:{fixed_range_outcome:string;reverse_watch:string;range_completion_minutes:Record<string,number>;events:{kind:string;minute:number;level?:number;close_reference?:number}[]};
  continuation_research?:{profile:string;status:string;ote_lower?:number;ote_upper?:number;ote_center?:number;midpoint?:number;events:{kind:string;minute:number;entry_reference?:number;invalidation_reference?:number;target_reference?:number;close?:number}[]};
};
type Snapshot={
  account_id:string; market:Market; session_date:string; cutoff_minute:number;
  requested_cutoff_minute?:number; version:string;
  status:'WAITING'|'SCANNING'|'OBSERVED'|'INCOMPLETE'|'UNAVAILABLE';
  signals:Signal[]; coverage:string[]; diagnostics:Record<string,number>;
  limitations:string[]; gift_nifty:string; author_verified:false; live_execution:false;
  archive_status?:'SAVED'|'UNAVAILABLE'; archive_digest?:string|null;
  expiry_context?:{status:string;observations:{symbol:string;side:'CE'|'PE';strike:number;expiry:string;range:string;model:string;confirmation_minute:number;index_invalidation:number;index_target:number;index_close:number;premium_close_reference:number|null}[]};
  weekly_contract_reference?:{status:string;expiry?:string;ce_strike?:number;pe_strike?:number};
  htf_context?:{status:string;as_of_minute:number;peer_market?:Market;periods?:{period:string;status:string;spot_prior?:{high:number;low:number};spot_current?:{open:number;close:number};peer_current?:{open:number;close:number};low_nonconfirmation?:boolean;high_nonconfirmation?:boolean}[]};
};
const marketName=(m:Market)=>m==='BANKNIFTY'?'BANK NIFTY':m;
const money=(n:number|null|undefined)=>typeof n==='number'&&Number.isFinite(n)?n.toFixed(2):'—';
const clock=(m:number)=>Number.isFinite(m)?String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0'):'—';
const time=(ms:number)=>new Date(ms).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata',hour12:false,hour:'2-digit',minute:'2-digit'});
const expiry=(s:string)=>new Date(s+'T00:00:00Z').toLocaleDateString('en-GB',{day:'numeric',month:'short',timeZone:'UTC'});
const reasons:Record<string,string>={
  SCAN_IN_PROGRESS:'Fetching closed candles',
  MARKET_CLOSED:'Market closed',
  WAITING_FOR_OPENING_RANGE:'Waiting for opening range',
  INDEX_HISTORY_UNAVAILABLE:'Index candles unavailable',
  INDEX_HISTORY_GAP:'Index history incomplete',
  OPTION_HISTORY_UNAVAILABLE:'Option candles unavailable',
  ATM_PAIR_UNAVAILABLE:'ATM pair unavailable',
  ALIGNED_CANDLE_COVERAGE_INCOMPLETE:'Synchronized history incomplete',
  HISTORY_BUDGET_PARTIAL:'Some historical contracts were omitted by the request budget',
  BROKER_LOGIN_REQUIRED:'Kite login required',
  MARKET_DATA_PERMISSION_REQUIRED:'Market-data permission required',
  ACCOUNT_OR_SESSION_CHANGED:'Account or session changed',
  BROKER_RATE_LIMIT:'Broker request limit reached',
  MARKET_DATA_UNAVAILABLE:'Market data unavailable',
  SCAN_TIMEOUT:'Market data scan timed out',
  SCAN_CAPACITY_REACHED:'Scanner capacity reached',
  EXCHANGE_CALENDAR_UNKNOWN:'Exchange calendar unavailable',
  SPECIAL_SESSION_NOT_MODELED:'Special session is outside this ORT model',
  PREVIOUS_SESSION_UNAVAILABLE:'Previous regular session not verified',
  PREVIOUS_INDEX_HISTORY_UNAVAILABLE:'Previous-session index history unavailable',
  ARCHIVE_WRITE_FAILED:'Historical evidence could not be saved',
  GIFT_HISTORY_INCOMPLETE:'GIFT Nifty history incomplete',
};
const variants:Record<string,string>={STRICT_MODEL_ONE:'Model #1',STAGGERED_MODEL_ONE:'Staggered Model #1',TWO_SMT_EXCEPTION:'Two-SMT exception',SYMMETRIC_PE_REFERENCE:'Symmetric PE research'};
const outcomes:Record<string,string>={
  TARGET_TOUCHED:'Target touched',
  STOP_TOUCHED:'Invalidation touched',
  AMBIGUOUS_SAME_BAR:'Both levels touched in one candle — order unknown',
  COVERAGE_GAP:'Outcome unknown — candle gap',
  OPEN_OR_UNOBSERVED:'No subsequent level touch observed',
};

function OrtCard({row,onOpenChart}:{row:Signal;onOpenChart?:(symbol:string)=>void}){
  const delta=row.last_closed_price==null?null:row.last_closed_price-row.entry;
  const tone=delta==null||delta===0?'flat':delta>0?'up':'down';
  return <article className="apx-card" aria-label={row.symbol}>
    <div className="apx-card-top">
      <div className="apx-contract apx-contract-title">
        <strong>{marketName(row.underlying)} {row.strike} <span className="apx-side" data-side={row.side}>{row.side}</span></strong>
        <p className="apx-muted">{expiry(row.expiry)} · {row.model} · {row.range}</p>
      </div>
      <div className="apx-card-status"><time className="apx-signal-time" dateTime={new Date(row.timestamp_ms).toISOString()}>{time(row.timestamp_ms)} IST</time>
        <span className="apx-status" data-tone="neutral">{row.q4?'Q4 observation':variants[row.variant??'']??'Reference candidate'}</span></div>
    </div>
    <div className="apx-price-board"><dl className="apx-option-hero">
      <div className="apx-entry-anchor" data-kind="entry"><dt>Entry reference</dt><dd>{money(row.entry)}</dd></div>
      <div className="apx-hero-primary"><dt>Last closed premium</dt><dd className="apx-current-value"><span>{money(row.last_closed_price)}</span>
        <span className="apx-entry-delta" data-tone={tone}>{delta===null?'—':(delta>0?'+':'')+money(delta)} pts <span>from entry</span></span></dd></div>
      <div className="apx-stock-ltp"><dt>Index at signal</dt><dd>{money(row.spot_at_signal)}</dd></div>
    </dl></div>
    <details className="apx-signal-details">
      <summary><span className="apx-summary-state"><span className="apx-status" data-tone={row.outcome==='TARGET_TOUCHED'?'good':row.outcome==='STOP_TOUCHED'?'danger':'neutral'}>{outcomes[row.outcome]??'Outcome unknown'}</span></span><span className="apx-details-label">Details<span aria-hidden="true" className="apx-disclosure-chevron"/></span></summary>
      <div className="apx-expanded-content">
        <div className="apx-target-line"><div className="apx-level-legend"><div className="apx-targets" role="group" aria-label="ORT premium reference levels" style={{gridTemplateColumns:'repeat(3,minmax(0,1fr))'}}>
          <div className="apx-target apx-stop-level"><span className="apx-target-label">Invalidation</span><strong>{money(row.stop)}</strong></div>
          <div className="apx-target"><span className="apx-target-label">Entry</span><strong>{money(row.entry)}</strong></div>
          <div className="apx-target" data-hit={row.outcome==='TARGET_TOUCHED'}><span className="apx-target-label">Range target</span><strong>{money(row.target)}</strong></div>
        </div></div></div>
        <dl className="apx-fields">
          <div className="apx-field"><dt>Index</dt><dd>{row.index_structure}</dd></div>
          <div className="apx-field"><dt>CE</dt><dd>{row.ce_structure}</dd></div>
          <div className="apx-field"><dt>PE</dt><dd>{row.pe_structure}</dd></div>
          <div className="apx-field"><dt>GIFT Nifty</dt><dd>{row.gift_structure?.kind??'Not observed'}</dd></div>
          {row.reference_session_date&&<div className="apx-field"><dt>Reference session</dt><dd>{row.reference_session_date}</dd></div>}
          {row.model_one_pairs&&<div className="apx-field"><dt>Model #1 confirmation</dt><dd>{['primary','opposite','index'].filter(k=>row.model_one_pairs?.[k as keyof NonNullable<Signal['model_one_pairs']>]).length}/3 charts</dd></div>}
          <div className="apx-field"><dt>Structural risk</dt><dd>{money(row.invalidation_pct)}%</dd></div>
          <div className="apx-field"><dt>{row.divergence} difference</dt><dd>{money(row.smt_points)} pts</dd></div>
          <div className="apx-field"><dt>Stated band</dt><dd>{row.smt_minimum}–{row.smt_upper} pts</dd></div>
          {row.smt_aligned_points!=null&&<div className="apx-field"><dt>Time-aligned SMT</dt><dd>{money(row.smt_aligned_points)} pts</dd></div>}
          {row.smt_range_gap!=null&&<div className="apx-field"><dt>Range SMT</dt><dd>{money(row.smt_range_gap)} pts</dd></div>}
          {row.sweep_minute!=null&&<div className="apx-field"><dt>Range sweep</dt><dd>{clock(row.sweep_minute)}</dd></div>}
          <div className="apx-field"><dt>Purge candle</dt><dd>{clock(row.purge_minute)}</dd></div>
          <div className="apx-field"><dt>Model #1 candle</dt><dd>{clock(row.confirmation_minute)}</dd></div>
          <div className="apx-field"><dt>Model #1 body level</dt><dd>{money(row.model_one_level)}</dd></div>
          {row.model_one_closes&&<div className="apx-field"><dt>Primary / opposite / index closes</dt><dd>{[row.model_one_closes.primary,row.model_one_closes.opposite,row.model_one_closes.index].map(v=>v==null?'—':clock(v+5)).join(' / ')}</dd></div>}
          <div className="apx-field"><dt>Range low / high</dt><dd>{money(row.range_low)} / {money(row.range_high)}</dd></div>
        </dl>
        {row.classical_research&&<p className="apx-muted">Classical 1H / 5M research · manipulation {clock(row.manipulation_minute??0)} IST · key-level selection not author-verified.</p>}
        {row.expiry_day&&<p className="apx-muted">Expiry day · premium decay caveat from the author. Index-led entry rules remain unverified.</p>}
        {row.entry_geometry&&<div className="apx-field"><strong>Entry geometry</strong><p>Purge O/H/L/C: {[row.entry_geometry.purge_open,row.entry_geometry.purge_high,row.entry_geometry.purge_low,row.entry_geometry.purge_close].map(money).join(' / ')}</p><p>Confirmation O/H/L/C: {[row.entry_geometry.primary_confirmation_open,row.entry_geometry.primary_confirmation_high,row.entry_geometry.primary_confirmation_low,row.entry_geometry.primary_confirmation_close].map(money).join(' / ')}</p><p className="apx-muted">Entry selection not yet verified. OHLC does not establish high/low order.</p></div>}
        {row.management&&<div className="apx-field"><strong>Range management</strong><p>Fixed target: {outcomes[row.management.fixed_range_outcome]??row.management.fixed_range_outcome.replaceAll('_',' ')}</p><p>Reverse Model #1: {row.management.reverse_watch.replaceAll('_',' ')}</p>{row.management.events.map((event,i)=><p key={i}>{clock(event.minute+5)} · {event.kind.replaceAll('_',' ')}{event.level!=null?' · '+money(event.level):event.close_reference!=null?' · '+money(event.close_reference):''}</p>)}<p className="apx-muted">Alternative research observations, not order or fill history.</p></div>}
        {row.symmetric_pe_reference&&<p className="apx-muted">Symmetric PE geometry is a research interpretation.</p>}
        {row.continuation_research&&<div className="apx-field"><strong>OTE / KOD research</strong><p className="apx-muted">Supporting CRT/ICT rules; not verified author entries.</p>{row.continuation_research.ote_lower!=null&&<p>OTE {money(row.continuation_research.ote_lower)}–{money(row.continuation_research.ote_upper)} · 70.5% {money(row.continuation_research.ote_center)}</p>}{row.continuation_research.midpoint!=null&&<p>CRT midpoint {money(row.continuation_research.midpoint)}</p>}{row.continuation_research.events.map((event,i)=><p key={i}>{clock(event.minute+5)} · {event.kind==='KOD_RESEARCH'?'KOD candidate':'OTE zone touched'} · {money(event.entry_reference??event.close)}</p>)}<p className="apx-muted">{row.continuation_research.status.replaceAll('_',' ')}</p></div>}
        {row.alternate_references.length>0&&<p className="apx-muted">Other matched references: {row.alternate_references.join(', ')}</p>}
        <p className="apx-muted">Closed-candle observation; entry, invalidation and target are not fills. Author fidelity is not yet verified.</p>
        {onOpenChart&&<button type="button" onClick={()=>onOpenChart(row.symbol)}>Open option chart</button>}
      </div>
    </details>
  </article>;
}

export function OrtBoard({onOpenChart}:{onOpenChart?:(symbol:string)=>void}){
  const simulation=useIsSimulation();
  const accounts=useKiteAccounts();
  const account=accounts.isSuccess?(accounts.data?.active_id??''):'';
  const [market,setMarket]=useState<Market|'ALL'>('ALL');
  const [side,setSide]=useState<'ALL'|'CE'|'PE'>('ALL');
  const [setup,setSetup]=useState('ALL');
  const queries=useQueries({queries:MARKETS.map(m=>({
    queryKey:['ort-signals',account,m],
    queryFn:async({signal}:{signal:AbortSignal})=>{
      const data=await api.get<Snapshot>('/api/v1/kite/ort/signals?market='+m+'&account_id='+encodeURIComponent(account),{signal});
      if(data.account_id!==account||data.market!==m||data.live_execution!==false||data.author_verified!==false)throw new Error('ORT account or reference mode could not be confirmed.');
      return data;
    },
    enabled:!!account&&!simulation,
    retry:false, staleTime:0, gcTime:0,refetchOnMount:'always' as const,
    refetchInterval:(query:{state:{data?:Snapshot;error:unknown}})=>query.state.data?.status==='SCANNING'?3000:30000,
    refetchIntervalInBackground:false,
  }))});
  const observations=queries.map((q,i)=>({market:MARKETS[i],q,data:!simulation&&!q.isError&&q.data?.account_id===account?q.data:undefined}));
  const rows=observations.flatMap(x=>x.data?.signals??[]).filter(row=>(market==='ALL'||row.underlying===market)&&(side==='ALL'||row.side===side)&&(setup==='ALL'||(setup==='TWO_SMT_EXCEPTION'?row.variant===setup:row.model===setup)))
    .sort((a,b)=>b.timestamp_ms-a.timestamp_ms||a.id.localeCompare(b.id));
  const relevant=observations.filter(x=>market==='ALL'||x.market===market);
  const complete=relevant.every(x=>x.data?.status==='OBSERVED');
  const active=relevant.some(x=>x.q.isFetching||x.data?.status==='SCANNING');
  const limitations=observations.find(x=>x.data)?.data?.limitations??[];
  const blocked=simulation||!account;
  return <section className="apex-board" aria-label="Options Range Theory signals">
    <header className="apx-header">
      <div className="apx-header-top"><div><h2 className="apx-title">ORT</h2><p className="apx-subtitle">Options Range Theory · 5-minute reference signals</p></div><button type="button" disabled={blocked} onClick={()=>{for(const q of queries)void q.refetch();}}>Refresh</button></div>
      <p className="apx-mode-note">Author-aligned reconstruction · signals only · no order execution</p>
      <div className="apx-segment" role="group" aria-label="Market">{(['ALL',...MARKETS] as const).map(m=><button key={m} type="button" aria-pressed={market===m} onClick={()=>setMarket(m)}>{m==='ALL'?'All':marketName(m)}</button>)}</div>
      <div className="apx-segment" role="group" aria-label="Option type">{(['ALL','CE','PE'] as const).map(s=><button key={s} type="button" aria-pressed={side===s} onClick={()=>setSide(s)}>{s==='ALL'?'All options':s}</button>)}</div>
      <div className="apx-segment" role="group" aria-label="ORT setup">{[['ALL','All setups'],['30M CRT','Morning'],['90M ORT','Quarter'],['Classical 1H CRT','Classical'],['Previous-day ORT','Previous day'],['TWO_SMT_EXCEPTION','Two SMT']].map(([v,label])=><button key={v} type="button" aria-pressed={setup===v} onClick={()=>setSetup(v)}>{label}</button>)}</div>
    </header>
    {simulation?<p className="apx-notice">ORT requires a real Kite market-data session. Simulation data is not used.</p>:!account?<p className="apx-notice">{accounts.isPending?'Checking Kite account…':accounts.isError?'Unable to read the active Kite account.':'Connect an active Kite account to scan.'}</p>:<div className="apx-section">
      <div className="apx-section-head"><h3>{rows.length} reference candidates</h3><span className="apx-muted">{active?'Scanning…':'Closed-candle snapshots'}</span></div>
      {relevant.map(({market:m,q,data})=><div key={m} className="apx-section-head">
        <strong>{marketName(m)}</strong>
        <span className="apx-status" data-tone={data?.status==='OBSERVED'?'good':q.isError||data?.status==='UNAVAILABLE'||data?.status==='INCOMPLETE'?'warn':'neutral'}>
          {q.isError?'Data request failed':data?data.status.replaceAll('_',' ')+' · '+data.session_date+(data.cutoff_minute>=555?' · '+clock(data.cutoff_minute):''):'Waiting'}
        </span>
        {data?.requested_cutoff_minute!==undefined&&data.requested_cutoff_minute>data.cutoff_minute&&<p className="apx-mode-note">Showing previous observation while the newer scan is pending or unavailable.</p>}
        {data?.coverage.length? <p className="apx-mode-note">{data.coverage.map(c=>reasons[c]??c.replaceAll('_',' ')).join(' · ')}</p>:null}
      </div>)}
      {rows.length?<div className="apx-list">{rows.map(row=><OrtCard key={row.id} row={row} onOpenChart={onOpenChart}/>)}</div>:<div className="apx-empty">
        <strong>{active?'Evaluating closed candles':complete?'No matching reference candidates':'Signal coverage incomplete'}</strong>
        <span>{complete?'No setup matched the currently reconstructed rules and selected filters.':'Missing, unobserved or pending data is not evidence of no setup.'}</span>
      </div>}
      <details className="apx-disclosure"><summary>Expiry and weekly contract observations</summary><div className="apx-disclosure-body"><p className="apx-muted">Index-led expiry research only. Index levels are not option stops or targets. Weekly contracts are references, not entries.</p>{relevant.map(({market:m,data})=><div key={m}><strong>{marketName(m)}</strong><p className="apx-muted">Expiry model: {data?.expiry_context?.status?.replaceAll('_',' ')??'Not observed'}</p>{data?.expiry_context?.observations.map((r,i)=><div className="apx-field" key={r.symbol+'-'+r.confirmation_minute+'-'+i}><strong>{r.strike} {r.side} · {clock(r.confirmation_minute+5)} IST</strong><p>{r.model} · {r.range} · {expiry(r.expiry)}</p><p>Premium reference {money(r.premium_close_reference)} · Index {money(r.index_close)}</p><p>Index invalidation {money(r.index_invalidation)} · Index target {money(r.index_target)}</p></div>)}<p>Next-week contract reference: {data?.weekly_contract_reference?.status==='LISTED_PAIR'?`${data.weekly_contract_reference.ce_strike} CE / ${data.weekly_contract_reference.pe_strike} PE · ${expiry(data.weekly_contract_reference.expiry??'')}`:data?.weekly_contract_reference?.status?.replaceAll('_',' ')??'Not observed'}</p></div>)}</div></details>
      <details className="apx-disclosure"><summary>Higher-timeframe context</summary><div className="apx-disclosure-body"><p className="apx-muted">Calendar week/month observations only, not the author’s exact HTF quarter or entry rules. Context is as of the current scan, not the historic signal time.</p>{relevant.map(({market:m,data})=><div key={m}><strong>{marketName(m)}{data?.htf_context?.peer_market?' / '+marketName(data.htf_context.peer_market):''}</strong><p className="apx-muted">{data?.htf_context?.status??'Not observed'}{data?.htf_context?' · '+clock(data.htf_context.as_of_minute):''}</p>{data?.htf_context?.periods?.map(p=><div key={p.period}><strong>{p.period}</strong>{p.status==='OBSERVED'?<p>Prior range {money(p.spot_prior?.low)}–{money(p.spot_prior?.high)} · Open {money(p.spot_current?.open)} · {p.low_nonconfirmation?'Low nonconfirmation':'No low nonconfirmation'} · {p.high_nonconfirmation?'High nonconfirmation':'No high nonconfirmation'}</p>:<p className="apx-muted">{p.status.replaceAll('_',' ')}</p>}</div>)}</div>)}</div></details>
      <details className="apx-disclosure"><summary>Data coverage and rule fidelity</summary><div className="apx-disclosure-body">
        <p>GIFT Nifty uses the exact Kite NSEIX instrument when available. No proxy is substituted.</p>
        {relevant.map(({market:m,data})=><p key={'archive-'+m}>{marketName(m)} · Replay evidence: {data?.archive_status==='SAVED'?'Saved locally':data?.archive_status==='UNAVAILABLE'?'Unavailable':'Not yet recorded'}{data?.archive_digest?' · '+data.archive_digest.slice(0,12):''}</p>)}
        {relevant.map(({market:m,data})=><p key={'gift-'+m}>{marketName(m)} · GIFT Nifty: {data?.gift_nifty?.replaceAll('_',' ')??'Waiting'}</p>)}
        {relevant.map(({market:m,data})=><div key={m}><strong>{marketName(m)}</strong><dl className="apx-diagnostic-list">{Object.entries(data?.diagnostics??{}).map(([k,v])=><div key={k} style={{display:'contents'}}><dt>{k.replaceAll('_',' ')}</dt><dd>{v}</dd></div>)}</dl></div>)}
        {limitations.map(item=><p key={item} className="apx-muted">{item}</p>)}
      </div></details>
    </div>}
  </section>;
}
