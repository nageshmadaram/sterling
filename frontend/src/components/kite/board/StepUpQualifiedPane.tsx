import React, {useEffect,useState} from 'react';
import {useQuery} from '@tanstack/react-query';
import {useKiteStatus} from '../../../hooks/useKite';
import {useIsSimulation} from '../../../store/useViewStore';
import {api} from '../../../utils/api';
import './StepUpQualifiedPane.css';
import {StepUpQualificationAudit,type AuditRow} from './StepUpQualificationAudit';
import {useEditionStore} from '../../../studio/editionStore';

type Mode='unified'|'sector';
type Preview={status:string;reason:string;contract:{key:string;expiry:string;strike:number;lot_size:number}|null;bid?:number;ask?:number;quote_time?:string;one_lot_cash_inr?:number;round_trip_friction_inr?:number};
type Watch={rank?:number;sector_rank?:number;highlighted?:boolean;key:string;symbol:string;sector:string|null;watch_side:'CE'|'PE';ltp:number;entry:number;stop:number;target:number;reward_risk:number;received_at:string;trigger_time:string|null;market_state?:string;sector_state?:string;qualification_reason?:string;option_preview?:Preview};
type ManualPosition={key:string;contract:string;side:'CE'|'PE';quantity:number;entry_proxy:number;entry_at:number;stop_net_inr:number;initial_risk_inr:number;stage:string;peak_net_inr:number;exit_reason:string|null;target_extension?:{decision:string|null;profit_floor_net_inr:number|null}};
type ManualSignal={schema:string;state:string;received_at?:string;positions:ManualPosition[];recent_events:{kind:string;receipt_ms:number;signal_id:[string,number];reason?:string;contract?:{key:string};trade?:{contract:string;net:number;exit_reason:string}}[];candidate_gates:{key:string;side:string;contract:string|null;state:string;reason:string|null}[];live_execution:false;broker_positions:false};
type CoreObservation={key:string;symbol:string;watch_side:'CE'|'PE';ltp:number;entry:number;stop:number;target:number;received_at:string;trigger_time:string;transitions:number;stage:number|null;state:string;reason:string;actionable:false;live_execution:false};
type Scan={adopted_unified?:ManualSignal|null;unified?:{qualified_all?:{unified:Watch[];sectoral:Watch[]};raw_watches?:Watch[];core_observations?:CoreObservation[];audit?:AuditRow[]};evaluated_at?:string;signal_source:string;mode:Mode;market_open:boolean;reason:string|null;watches:Watch[];original_ticker:{expected:number;supported:number;observed:number;unsupported:Record<string,string>;invalid?:Record<string,string>;opening_missing?:number;subscription_issue?:string|null;queue_depth?:number;feed_blocked:boolean;raw_watch_count:number}|null;fresh_count:number;reference_count:number;classification_issue:string|null;live_execution:boolean};
type UniverseEvidence={evaluated_at:string;catalog_count:number;selected_count:number;scanner_count:number;reference_count:number;requested_listing_count:number;identity_quarantined:number;classification_issue:string|null;sector_mapping_coverage:number|null;market_open:boolean;observed_listing_count:number|null;fresh_reference_count:number|null;raw_watch_count:number|null;unified_qualified_count:number|null;sectoral_qualified_count:number|null;feed_blocked:boolean;adopted_state:string|null;adopted_config_status?:string|null;adopted_history_status:string|null;unified_gate_reasons?:Record<string,number>;sectoral_gate_reasons?:Record<string,number>};
type RuntimeEvidence={universe_evidence?:UniverseEvidence|null;subscription_issue?:string|null;unsupported_candidates?:number|null;ticker_ingress_counts?:Record<string,number>|null;schema:string;runtime_source_commit:string|null;checked_at:string;session_date:string;market_phase:string;account_ready:boolean;worker_enrolled:boolean;ticker_connected:boolean;supervisor_last_cycle_at:string|null;context_last_receipt_at:string|null;context_batch_span_seconds:number|null;observed_history_status:string|null;expected_tokens:number;opening_observed:number;invalid_openings:number;queue_depth:number;overflow:boolean;reason:string|null;live_execution:false;profitability_verified:false};
const px=(v:number|undefined)=>typeof v==='number'&&Number.isFinite(v)?v.toFixed(2):'—';

export function StepUpQualifiedPane({mode}:{mode:Mode}){
  const studio=useEditionStore(state=>state.pref.edition==='studio');
  const broker=useKiteStatus();
  const sim=useIsSimulation();
  const account=(broker.data as {account_id?:string|null}|undefined)?.account_id??'';
  const enabled=!sim&&!!account&&broker.data?.connected===true;
  const [side,setSide]=useState<'ALL'|'CE'|'PE'>('ALL');
  const [now,setNow]=useState(Date.now);
  useEffect(()=>{const timer=window.setInterval(()=>setNow(Date.now()),1000);return()=>window.clearInterval(timer);},[]);
  const q=useQuery<Scan>({
    queryKey:['stepup-original-scan',account,mode],
    queryFn:({signal})=>api.get<Scan>('/api/v1/stepup/dynamic-scan?'+new URLSearchParams({account_id:account,source:'original',mode,...(mode==='unified'?{snapshot_only:'true'}:{})}),{signal}),
    enabled,retry:false,refetchInterval:mode==='unified'?(()=>{const ist=new Date(Date.now()+330*60_000);const minutes=ist.getUTCHours()*60+ist.getUTCMinutes();return ist.getUTCDay()>=1&&ist.getUTCDay()<=5&&minutes>=9*60&&minutes<15*60+30?5000:false;}):5000,gcTime:mode==='unified'?5*60_000:0,refetchOnWindowFocus:true
  });
  const data=enabled&&!q.isError&&q.data?.signal_source==='original'&&q.data.mode===mode&&q.data.live_execution===false&&now-q.dataUpdatedAt<=20000?q.data:undefined;
  const coverage=data?.original_ticker;
  const fresh=(r:Watch)=>{const age=now-Date.parse(r.received_at);return Number.isFinite(age)&&age>=0&&age<=10000;};
  const auditMode=mode==='sector'?'sectoral':'unified';
  const full=data?.unified?.qualified_all?.[auditMode];
  const previews=new Map((data?.watches??[]).map(r=>[r.key,r]));
  const watches=data?.market_open&&coverage&&!coverage.feed_blocked?(full??data.watches??[]).filter(r=>fresh(r)&&(side==='ALL'||r.watch_side===side)).map(r=>{const old=previews.get(r.key);return {...r,option_preview:old&&old.received_at===r.received_at&&old.watch_side===r.watch_side?old.option_preview:undefined};}):[];
  const raw=mode==='unified'&&data?.market_open?(data.unified?.raw_watches??[]).filter(r=>side==='ALL'||r.watch_side===side):[];
  const core=mode==='unified'&&data?.market_open&&coverage&&!coverage.feed_blocked?(data.unified?.core_observations??[]).filter(r=>r.actionable===false&&r.live_execution===false&&now-Date.parse(r.received_at)>=0&&now-Date.parse(r.received_at)<=10000&&(side==='ALL'||r.watch_side===side)):[];
  const adopted=mode==='unified'&&data?.adopted_unified?.schema==='stepup-unified-manual-signals-v1'&&data.adopted_unified.live_execution===false?data.adopted_unified:undefined;
  const adoptedFresh=adopted?.state==='OBSERVED'&&!!adopted.received_at&&now-Date.parse(adopted.received_at)>=0&&now-Date.parse(adopted.received_at)<=30000;
  const audit=data?.market_open&&data.evaluated_at&&data.evaluated_at.slice(11,16)<'15:00'?data.unified?.audit:undefined;
  const message=!enabled?'Connect a real Kite account.':q.isError?'Scanner unavailable; no cached watches are shown.':!data?'Waiting for fresh broker observations.':!data.market_open?'Market closed. The backend prepares the scanner before the next regular session.':studio&&!coverage?'Ticker evidence unavailable; no cached watches are shown.':coverage?.feed_blocked?'Ticker evidence incomplete. No qualified watches.':coverage?.opening_missing===coverage?.supported&&!!coverage?.supported?'Opening evidence missing. A complete new session is required.':data.reason??(!watches.length?'No currently qualified watches.':'');
  return <div className="stepup-signal-content">
    <div className="stepup-controls" aria-label="StepUp Next qualification">
      {(['ALL','CE','PE'] as const).map(s=><button key={s} type="button" className="stepup-btn" aria-pressed={side===s} onClick={()=>setSide(s)}>{s}</button>)}
    </div>
    {message&&<p className="stepup-next-message" role="status">{message}</p>}
    {coverage?.subscription_issue&&<p role="status">{coverage.subscription_issue}</p>}
    {data?.classification_issue&&<p role="status">Sector classification unavailable or invalid. Context-dependent watches may be withheld.</p>}
    {mode==='unified'&&<section aria-label="Adopted Unified manual signals">
      <div className="stepup-audit-heading"><strong>Unified option signals</strong><span className="stepup-sub">{adoptedFresh?'Observed':'Unavailable / stale'}</span></div>
      <p className="stepup-next-message">Real market data · modeled signal entries and net protection · not broker positions or automatic orders.</p>
      {!adoptedFresh&&<p role="status">{adopted?.state??'Waiting for adopted configuration'}</p>}
      {adopted&&!adoptedFresh&&adopted.positions.length>0&&<p role="alert">Prior modeled signal positions are not current; protection evidence unavailable.</p>}
      {adoptedFresh&&adopted?.positions.filter(p=>side==='ALL'||p.side===side).map(p=><article className="stepup-qualified-card" key={p.key}>
        <div className="stepup-qualified-head"><strong>{p.contract} · {p.side}</strong><span>{p.exit_reason?'EXIT SIGNAL':'ENTRY OBSERVED'}</span></div>
        <div className="stepup-qualified-levels"><span>Modeled entry <strong>{px(p.entry_proxy)}</strong></span><span>Net stop ₹<strong>{px(p.stop_net_inr)}</strong></span><span>Stage <strong>{p.stage}</strong></span></div>
        <div className="stepup-qualified-detail">{p.exit_reason??p.target_extension?.decision??'Initial / trailing protection active'} · {p.quantity} qty</div>
      </article>)}
      {adoptedFresh&&adopted?.candidate_gates.filter(p=>side==='ALL'||p.side===side).map(p=><div className="stepup-qualified-detail" key={p.key}>{p.key} · {p.contract??p.side} · {p.reason??'Premium confirmed; entry still requires later depth and portfolio checks'}</div>)}
      {adoptedFresh&&adopted?.recent_events.slice().reverse().map((e,i)=><div className="stepup-qualified-detail" key={e.receipt_ms+'-'+i}>{new Date(e.receipt_ms).toLocaleTimeString('en-IN',{timeZone:'Asia/Kolkata'})} · {e.contract?.key??e.trade?.contract??e.signal_id[0]} · {e.kind==='PAPER_OPEN'?'ENTRY OBSERVED':e.kind==='PAPER_CLOSED'?'EXIT OBSERVED':e.kind} {e.reason??e.trade?.exit_reason??''}</div>)}
    </section>}
    <div className="stepup-audit-heading"><strong>{mode==='unified'?'Underlying qualification watches':'Qualified signals'}</strong><span className="stepup-sub">{watches.length} shown{full?" · all ranked qualifications":" · complete ranking unavailable"}</span></div>
    <div className="stepup-qualified-grid" aria-label="Qualified StepUp Next watches">
      {watches.length?watches.map(r=>{
        const p=r.option_preview, contract=p?.contract;
        const age=p?.quote_time?now-Date.parse(p.quote_time):Infinity;
        const observed=p?.status==='OBSERVED_DEPTH'&&age>=0&&age<=15000;
        const low=Math.min(r.stop,r.target),high=Math.max(r.stop,r.target);
        const pos=(value:number)=>high>low?Math.max(0,Math.min(100,100*(value-low)/(high-low))):50;
        return <article key={r.key} className={"stepup-qualified-card"+(r.highlighted?" stepup-ranked-highlight":"")} aria-label={r.symbol+' '+r.watch_side+' underlying watch'}>
          <div className="stepup-qualified-head"><div><strong>{r.rank!=null&&<span className="stepup-rank">#{r.rank} </span>}{r.symbol} {contract?contract.strike+' ':''}<span className="stepup-watch-side" data-side={r.watch_side}>{r.watch_side}</span></strong><span className="stepup-sub">{contract?.expiry??'Contract unavailable'} · {r.sector??'Unclassified'}</span></div><span className="stepup-sub">{r.highlighted?(mode==="unified"?"Top 5 · ":"Sector top 2 · "):""}Watch · {r.trigger_time??'—'} IST</span></div>
          <div className="stepup-qualified-levels"><span>Underlying entry <strong>{px(r.entry)}</strong></span><span>Underlying LTP <strong>{px(r.ltp)}</strong></span><span>R/R <strong>{px(r.reward_risk)}</strong></span></div>
          <div className="stepup-qualified-detail">{observed?<span>Observed option bid {px(p?.bid)} · Ask {px(p?.ask)}</span>:<span>Option depth unavailable or stale</span>}</div>
          <details className="stepup-watch-details"><summary>Underlying levels &amp; option details</summary><div className="stepup-qualified-scale" aria-label={'Underlying stop '+px(r.stop)+', entry '+px(r.entry)+', target '+px(r.target)}>
            <span className="stepup-qualified-marker" style={{left:pos(r.entry)+'%'}} title="Original ladder entry"/>
            <span className="stepup-qualified-spot" style={{left:pos(r.ltp)+'%'}} title="Observed underlying LTP"/>
          </div>
          <div className="stepup-qualified-levels"><span>{r.watch_side==='CE'?'Stop':'Target'} <strong>{px(low)}</strong></span><span>Entry <strong>{px(r.entry)}</strong></span><span>{r.watch_side==='CE'?'Target':'Stop'} <strong>{px(high)}</strong></span></div>
          <div className="stepup-qualified-detail"><span>{r.key} · Lot {contract?.lot_size??'—'}</span><span>Market {r.market_state??'UNKNOWN'} · Sector {r.sector_state??'UNKNOWN'}</span><span>Signal {r.trigger_time??'—'} IST</span></div>
          <div className="stepup-qualified-detail">{observed&&<span>One-lot cash ₹{px(p?.one_lot_cash_inr)} · modeled friction ₹{px(p?.round_trip_friction_inr)}</span>}<span>Underlying watch; no executable option entry.</span></div>
        </details></article>;
      }):null}
    </div>
    {mode==='unified'&&data?.market_open&&<details className="stepup-watch-details">
      <summary>Core ladder transitions · {data.unified?.core_observations?core.length:'Unavailable'}</summary>
      <p className="stepup-next-message">Fresh underlying transitions before additional qualification. Not PHP parity, option recommendations or entry signals.</p>
      {core.map(r=><div className="stepup-qualified-detail" key={r.key}>
        <strong>{r.symbol} · {r.watch_side}</strong> · {r.trigger_time} IST · Entry {px(r.entry)} · Stop {px(r.stop)} · Target {px(r.target)} · {r.stage==null?'Evidence unavailable':'Stage '+r.stage} · {r.reason}
      </div>)}
    </details>}
    {mode==='unified'&&data?.market_open&&<section aria-label="Original StepUp candidates">
      <div className="stepup-audit-heading"><strong>Ticker-confirmed underlying watches</strong><span className="stepup-sub">{raw.length} · before market/sector qualification</span></div>
      <p className="stepup-next-message">Underlying observations only. No option entry or execution authority. Qualification reasons are shown in the audit.</p>
      {raw.map(r=><div className="stepup-qualified-detail" key={r.key}>
        <strong>{r.symbol} · {r.watch_side}</strong> · {fresh(r)?'Observed':'Stale — historical observation only'} · Entry {px(r.entry)} · Stop {px(r.stop)} · Target {px(r.target)} · {audit?.find(a=>a.key===r.key)?.unified.reason??'Qualification evidence unavailable'}
      </div>)}
    </section>}
    <StepUpQualificationAudit rows={audit} mode={auditMode}/>
  </div>;
}

/** Passive runtime evidence belongs to StepUp settings, not the signal board. */
export function StepUpRuntimeSettings(){
  const broker=useKiteStatus();
  const sim=useIsSimulation();
  const account=(broker.data as {account_id?:string|null}|undefined)?.account_id??'';
  const [diagnosticsOpen,setDiagnosticsOpen]=useState(false);
  const [copyState,setCopyState]=useState('');
  const evidenceQuery=useQuery<RuntimeEvidence>({queryKey:['stepup-next-runtime-evidence',account],
    queryFn:({signal})=>api.get<RuntimeEvidence>('/api/v1/stepup/next-runtime-status?'+new URLSearchParams({account_id:account}),{signal}),
    enabled:!sim&&!!account&&diagnosticsOpen,retry:false,gcTime:0,refetchInterval:diagnosticsOpen?10000:false});
  const evidence=!sim&&!!account&&diagnosticsOpen&&!evidenceQuery.isError&&evidenceQuery.data?.schema==='stepup-next-runtime-evidence-v1'&&evidenceQuery.data.live_execution===false&&evidenceQuery.data.profitability_verified===false?evidenceQuery.data:undefined;
  useEffect(()=>setCopyState(''),[account,diagnosticsOpen,evidence?.checked_at]);
  return <div className="stepup-runtime-settings">
    <details open={diagnosticsOpen} onToggle={e=>setDiagnosticsOpen(e.currentTarget.open)}>
      <summary>Runtime verification</summary>
      <p className="stepup-sub">Read-only worker status. Does not request market quotes or activate orders.</p>
      {evidence?<><div className="stepup-qualified-detail">
        <span>Backend release: {evidence.runtime_source_commit??'UNKNOWN'}</span>
        <span>Session: {evidence.session_date} · {evidence.market_phase}</span>
        <span>Worker: {evidence.worker_enrolled?'Enrolled':'Not enrolled'} · Ticker: {evidence.ticker_connected?'Connected':'Not connected'}</span>
        <span>Opening observations: {evidence.worker_enrolled?evidence.opening_observed+'/'+evidence.expected_tokens:'Unavailable'} · Invalid ticker paths: {evidence.worker_enrolled?evidence.invalid_openings:'—'}</span>
        {evidence.subscription_issue&&<span>Subscription: {evidence.subscription_issue}</span>}
        {evidence.ticker_ingress_counts&&<span>Matched ticker events {evidence.ticker_ingress_counts.matched_ticker_events??0} · Parsed without exception {evidence.ticker_ingress_counts.parsed_ticker_events??0} · Invalid parser events {evidence.ticker_ingress_counts.invalid_ticker_events??0}</span>}
        {evidence.universe_evidence?<><span>Last completed universe evaluation: {evidence.universe_evidence.evaluated_at}</span>
          <span>Discovered {evidence.universe_evidence.catalog_count} · Selected {evidence.universe_evidence.selected_count} · Unique scanner candidates {evidence.universe_evidence.scanner_count}</span>
          <span>Requested listings {evidence.universe_evidence.requested_listing_count} · Observed {evidence.universe_evidence.observed_listing_count??'—'} · Unsupported ticker candidates {evidence.unsupported_candidates??'—'}</span>
          <span>Fresh market references {evidence.universe_evidence.fresh_reference_count??'—'}/{evidence.universe_evidence.reference_count} · Sector mapping {evidence.universe_evidence.sector_mapping_coverage==null?'—':(100*evidence.universe_evidence.sector_mapping_coverage).toFixed(1)+'%'} · Quarantined listings {evidence.universe_evidence.identity_quarantined}</span>
          <span>Raw watches {evidence.universe_evidence.raw_watch_count??'—'} · Unified qualified {evidence.universe_evidence.unified_qualified_count??'—'} · Sectoral qualified {evidence.universe_evidence.sectoral_qualified_count??'—'}</span>
          <span>Ticker evidence {evidence.universe_evidence.feed_blocked?'Blocked':'Not blocked'} · Adopted configuration {evidence.universe_evidence.adopted_config_status??'Not evaluated'} · Adopted signals {evidence.universe_evidence.adopted_state??'Not evaluated'} · Option history {evidence.universe_evidence.adopted_history_status??'—'}</span>
          {evidence.universe_evidence.classification_issue&&<span>{evidence.universe_evidence.classification_issue}</span>}
          {evidence.universe_evidence.market_open&&<details><summary>Qualification rejection counts</summary>{(['unified','sectoral'] as const).map(mode=><div key={mode}><strong>{mode==='unified'?'Unified':'Sectoral'}</strong>{Object.entries(evidence.universe_evidence?.[mode==='unified'?'unified_gate_reasons':'sectoral_gate_reasons']??{}).sort((a,b)=>b[1]-a[1]).map(([reason,count])=><div key={reason}>{reason}: {count}</div>)}</div>)}</details>}</>:<span>Universe coverage unavailable; no completed original evaluation in this worker.</span>}
        <span>Last worker cycle: {evidence.supervisor_last_cycle_at??'Unavailable'}</span>
        <span>Last context receipt: {evidence.context_last_receipt_at??'Unavailable'} · Batch span: {evidence.context_batch_span_seconds??'—'} s</span>
        <span>History: {evidence.observed_history_status??'Unavailable'} · Queue: {evidence.queue_depth}{evidence.overflow?' · Overflow':''}</span>
        {evidence.reason&&<span>{evidence.reason}</span>}
      </div><button type="button" className="stepup-btn" onClick={async()=>{
        try{await navigator.clipboard.writeText(JSON.stringify(evidence,null,2));setCopyState('Copied.');}
        catch{setCopyState('Clipboard unavailable; select the evidence below.');}
      }}>Copy runtime evidence</button>
      <span role="status">{copyState}</span>
      {copyState.startsWith('Clipboard unavailable')&&<textarea readOnly aria-label="Runtime evidence JSON" value={JSON.stringify(evidence,null,2)}/>}</>:<p role="status">{evidenceQuery.isError?'Runtime endpoint unavailable. Verify the deployed release.':'No current authenticated runtime evidence.'}</p>}
    </details>
  </div>;
}
