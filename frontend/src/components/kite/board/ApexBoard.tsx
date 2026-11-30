import React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../../utils/api';
import { k } from '../../../styles/kiteUI';

type PaperPosition = { token: number; symbol: string; signal_sequence: number; phase: string; reason: string | null; entry: string | null; entry_cap: string; last_bid: string | null; high_water: string | null; desired_stop: string | null; trail_distance: string | null; net_point_floor: string | null; target: string; last_quote_ms: number | null };
type PaperProbability = { plan_digest:string;source_fingerprint:string;last_evidence_day:string;expires:string;floor:string;minimum_known:number;side_probability:Record<string,string>;side_known:Record<string,number>;calibrated:false;live_eligible:false };
type SessionCapital = {initial_inr:string;prior_net_inr:string;opening_inr:string;daily_loss_limit_inr:string;prior_sessions:number};
type Runtime = { regime?:{window:number;observations:Record<string,number>}|null; session_capital?:SessionCapital|null; paper_probability?:PaperProbability|null; signals: number; rejected: number; active_paths: number; reserved_positions: number; net_inr: string; halted: boolean; admissions: number; last_sequence: number | null; policy?: { mode: string; protect_net_point: boolean; max_deceleration?: string | null }; ranking?: { window_ms: number; recent_candidates: {token:number;symbol:string;score:string;age_ms:number}[] } | null; diagnostics?: Record<string, number>; exit_reasons?: Record<string, number>; positions?: PaperPosition[] };
type Capture = { started: boolean; connected?: boolean; dropped?: number; buffered?: number; sequence?:number; invalid?:number; token_count?:number; epoch?:number };
type Status = { provisioning?:{config:string;db:string;validation:string}; transitioning?:boolean; validating?:boolean; start_blockers?:string[]; market_phase?:string; account_scope?:string|null; phase: string; mode: 'PAPER'; live_execution: false; configured: boolean; run: string | null; error?: string | null; runtime: Runtime | null; capture: Capture | null };
type Event = { kind: string; token: number; symbol?: string; signal_sequence: number; status?: string; reason?: string; entry?: string; exit?: string; entry_cap?: string; initial_stop?: string; target?: string; net_inr?: string | null };
type Evidence = { signals: number; closed: number; no_fill: number; unresolved: number; one_point_closed: number; profitable_closed: number; net_observed_inr: string; observed_net_per_signal_inr: string | null; point_capture_lower: string | null; point_capture_upper: string | null; calibrated: false; live_eligible: false };
type Provenance = { experiment_id: string; fingerprint: string; recorded_at_creation: boolean };
type Coverage = { admitted_frames: number; unknown_admission: number; internal_sequence_gaps: number; complete_exchange_coverage: false };
type Report = { history_state?:string; run?:string; account_scope?:string|null; session_date?:string; last_signal_frame_ms?:number|null; recorded_frames: number | null; recent_events: Event[]; evidence?: Evidence; provenance?: Provenance | null; capture_coverage?: Coverage };
type ValidationPortfolio = {label:string;original_signals:number;admissions:number;closed:number;unresolved:number;complete_net_inr:string|null;observed_net_inr:string;realized_drawdown_inr:string;sessions:number;zero_opportunity_sessions:number};
type ValidationResult = {status:string;account_scope?:string;failures:string[];plan_digest?:string|null;experiment_fingerprint?:string|null;holdout_sessions?:string[];portfolios?:ValidationPortfolio[];capture_coverage?:{session:string;recorded_frames:number;admitted_frames:number;observed_disconnects:number|null;window_start?:string|null;entry_end?:string|null;window_end?:string|null;max_observed_gap_ms?:number|null;window_coverage_matched?:boolean|null}[]};
const base = '/api/v1/apex';
const denied = (error: unknown) => (error as {status?:number}|null)?.status === 403;
const authFailed = (error: unknown) => denied(error) || (error as {status?:number}|null)?.status === 401;
const confirmedNonfills = new Set(['entry_expired','entry_rejected','entry_stop_invalidated','entry_risk_increased']);
const eventStatus = (e: Event) => e.status === 'NO_FILL' && !confirmedNonfills.has(e.reason ?? '') ? 'UNRESOLVED' : e.status ?? e.kind;
const percent = (v: string | null) => v !== null && Number.isFinite(Number(v)) && Number(v) >= 0 && Number(v) <= 1 ? (Number(v)*100).toFixed(1)+'%' : '—';
const money = (value: string | null | undefined) => value == null ? '—' : Number.isFinite(Number(value)) ? new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 }).format(Number(value)) : '—';

export function ApexBoard() {
  const qc = useQueryClient();
  const status = useQuery({ queryKey: ['apex-status'], queryFn: ({signal}) => api.get<Status>(base + '/status',{signal}), refetchInterval: query => authFailed(query.state.error) ? false : 2000, retry: false, gcTime:0, refetchOnMount:'always', refetchOnWindowFocus: query => !authFailed(query.state.error), refetchOnReconnect: query => !authFailed(query.state.error) });
  const report = useQuery({ queryKey: ['apex-report',status.data?.account_scope??null,status.data?.run??null], queryFn: ({signal}) => api.get<Report>(base + '/report',{signal}), enabled: status.isFetchedAfterMount && status.isSuccess && !!status.data?.account_scope && !authFailed(status.error), refetchInterval: query => authFailed(query.state.error) ? false : 5000, retry: false, gcTime:0, refetchOnMount:'always', refetchOnWindowFocus: query => !authFailed(query.state.error), refetchOnReconnect: query => !authFailed(query.state.error) });
  const control = useMutation({ mutationFn: (action: 'start' | 'stop') => api.post<Status>(base + '/' + action, {}), onSettled: () => { void qc.invalidateQueries({queryKey:['apex-status']}); void qc.invalidateQueries({queryKey:['apex-report']}); } });
  const validation = useMutation({mutationFn:()=>api.post<ValidationResult>(base+'/validation',{})});
  const forbidden = denied(status.error) || denied(report.error) || denied(control.error) || denied(validation.error);
  const unauthorized = [status.error,report.error,control.error,validation.error].some(authFailed);
  const identity = useQuery({
    queryKey: ['apex-access-identity'],
    queryFn: ({signal}) => api.get<{role:string}>('/api/v1/auth/me',{signal}),
    enabled: forbidden,
    retry: false, gcTime:0, refetchOnMount:'always', refetchOnWindowFocus:false,
  });
  const identityRole = identity.isSuccess && identity.isFetchedAfterMount ? identity.data?.role : undefined;
  const data = status.isError || unauthorized || !status.isFetchedAfterMount ? undefined : status.data;
  const reportData = report.data;
  const visibleReport = !report.isError && !unauthorized && report.isFetchedAfterMount && data?.account_scope && reportData && reportData.account_scope===data.account_scope && (!data.run || reportData.run===data.run) ? reportData : undefined;
  const validationResult = data?.account_scope && validation.data?.account_scope===data.account_scope ? validation.data : undefined;
  const rt = data?.runtime;
  const running = data?.phase === 'RUNNING';
  const reportUnavailable = report.isError && !authFailed(report.error);
  const startBlockers = data?.start_blockers ?? [];
  const transitioning = data?.transitioning === true;
  const validating = data?.validating === true;
  const marketPhase = data?.market_phase;
  const marketLabel = marketPhase==='closed'?'Closed':marketPhase==='continuous'?'Continuous session':marketPhase==='calendar_unknown'?'Calendar unavailable':marketPhase?marketPhase.replaceAll('_',' '):'Unknown';
  const lastSignal = visibleReport?.last_signal_frame_ms;
  const lastSignalLabel = typeof lastSignal==='number' && Number.isFinite(lastSignal) && Math.abs(lastSignal)<=8.64e15 ? new Date(lastSignal).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})+' IST' : 'Unknown';
  const switchingAccount = data?.phase === 'ACCOUNT_CHANGED';
  const cards = [
    ['Net paper P&L', money(rt?.net_inr)],
    ['Signals', rt?.signals ?? '—'],
    ['Active paths', rt?.active_paths ?? '—'],
    ['Risk reservations', rt?.reserved_positions ?? '—'],
    ['Rejected', rt?.rejected ?? '—'],
    ['Recorded frames', visibleReport?.recorded_frames ?? '—'],
    ['Latest recorded run signals', visibleReport?.evidence?.signals ?? '—'],
    ['Recorded observed net',money(visibleReport?.evidence?.net_observed_inr)],
  ];
  const panel: React.CSSProperties = { border: '1px solid '+k.border, borderRadius: 10, padding: 12, minWidth: 0, marginBottom: 12 };
  const action: React.CSSProperties = { borderWidth: 1, borderStyle: 'solid', borderColor: k.border, borderRadius: 8, background: k.bg, color: k.text, font: 'inherit', fontWeight: 600, padding: '10px 12px', minHeight: 44, minWidth: 0, cursor: 'pointer', overflowWrap: 'anywhere' };
  const primary: React.CSSProperties = { ...action, background: 'var(--k-brand)', color: '#fff', borderColor: 'var(--k-brand)' };
  const buttonStyle = (disabled: boolean, base: React.CSSProperties = action): React.CSSProperties => disabled ? {...base, background:k.bg, color:k.dim, borderColor:k.border, opacity:0.65, cursor:'not-allowed'} : base;
  const refresh = () => {
    control.reset();
    if (forbidden) void identity.refetch();
    if (authFailed(validation.error)) validation.reset();
    void status.refetch().then(result => { if(result.isSuccess) void qc.invalidateQueries({queryKey:['apex-report']}); });
  };
  const startDisabled = !data?.configured || startBlockers.length>0 || running || switchingAccount || transitioning || validating || control.isPending || validation.isPending || status.isError;
  // Stop is owner-scoped and idempotent on the server. A transient status
  // failure must not remove the operator's ability to request paper shutdown.
  // Authorization errors still hide every mutation control.
  const stopWithoutStatus = status.isError && !unauthorized;
  const stopDisabled = unauthorized || (!running && !switchingAccount && !transitioning && !stopWithoutStatus) || control.isPending;
  const evaluationDisabled = (data?.provisioning!=null && (data.provisioning.validation!=='PRESENT'||data.provisioning.db!=='PRESENT')) || !data?.account_scope || running || switchingAccount || transitioning || validating || control.isPending || validation.isPending || status.isError;
  const cell: React.CSSProperties = { padding: '8px 6px', textAlign: 'left', borderBottom: '1px solid ' + k.border, verticalAlign: 'top' };
  if (unauthorized) return <section aria-label="Sterling Apex automated strategy" style={{height:'100%',minWidth:0,overflow:'auto',padding:16,color:k.text,background:k.bg,fontSize:13,lineHeight:1.5}}>
    <header style={{display:'flex',justifyContent:'space-between',alignItems:'center',gap:8,flexWrap:'wrap',marginBottom:16}}>
      <h2 style={{fontSize:19,margin:0}}>Sterling Apex</h2>
      <span style={{border:'1px solid '+k.border,borderRadius:20,padding:'4px 10px',fontSize:11,fontWeight:600}}>PAPER ONLY</span>
    </header>
    <div style={panel}>
      <h3 style={{margin:'0 0 8px',fontSize:16}}>{forbidden?'Paper access not available':'Sign in required'}</h3>
      <p role="status" style={{color:k.dim,margin:'0 0 12px'}}>Engine: {forbidden?'Access restricted':'Sign-in required'} · Feed: Unknown · Risk: Unknown</p>
      <p role="alert" style={{margin:'0 0 12px'}}>{forbidden?'Apex paper access is not authorized for this session.':'Your Sterling session is not authorized. Sign in again to retrieve paper telemetry.'}</p>
      {forbidden&&<p style={{margin:'0 0 12px',overflowWrap:'anywhere'}}><strong>Session role: </strong>{identity.isFetching?'Checking…':identityRole==='admin'?'Administrator — API permission mismatch; contact the operator':identityRole==='user'?'Standard user — verify your account-scoped Apex configuration':'Not verified'}</p>}
      <p style={{color:k.dim,margin:'0 0 12px'}}>Open your Sterling account menu to verify your signed-in identity, then refresh access. A broker login alone does not provision Apex paper access. No signal count has been established.</p>
      <button type="button" style={action} onClick={refresh} disabled={status.isFetching}>{status.isFetching?'Checking access…':'Refresh access'}</button>
    </div>
    <p style={{color:k.dim}}>Paper controls, account data and research results are unavailable until access is verified. Live order submission is not supported.</p>
  </section>;
  return <section aria-label="Sterling Apex automated strategy" style={{height:'100%',minWidth:0,overflow:'auto',padding:12,color:k.text,background:k.bg,fontSize:13,lineHeight:1.45,boxSizing:'border-box'}}>
    <header style={{display:'flex',justifyContent:'space-between',alignItems:'flex-start',gap:12,flexWrap:'wrap'}}>
      <div><h2 style={{fontSize:18,margin:'0 0 5px'}}>Sterling Apex</h2><div style={{color:k.dim}}>Automated stock-option scalping · adaptive exits</div></div>
      <span style={{border:'1px solid '+k.border,borderRadius:20,padding:'4px 10px',fontSize:11,fontWeight:600}}>PAPER ONLY</span>
    </header>
    <p role="status" style={{color:data?.error||rt?.halted?k.red:k.text}}>Engine: {forbidden?'Access restricted':unauthorized?'Sign-in required':status.isError?'Unavailable':transitioning?'Transition in progress':data?.phase??'Loading'} · Feed: {!data?'Unknown':data.capture?.connected?'Connected':data.capture?.started?'Disconnected':'Not active'} · Risk: {rt?rt.halted?'HALTED':'Monitoring':'Unknown'}</p>
    <p style={{color:k.dim}}>Market: {marketLabel} · Latest recorded session: {visibleReport?.session_date??'Unknown'} · Last observed signal frame: {lastSignalLabel}</p>
    <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(min(100%,135px),1fr))',gap:8,marginBottom:12}}>
      <button type="button" style={buttonStyle(startDisabled,primary)} disabled={startDisabled} onClick={()=>control.mutate('start')}>{control.isPending&&control.variables==='start'?'Starting…':'Start paper algo'}</button>
      <button type="button" style={buttonStyle(stopDisabled)} disabled={stopDisabled} onClick={()=>control.mutate('stop')}>{control.isPending&&control.variables==='stop'?'Finalizing…':'Stop & finalize paper run'}</button>
      <button type="button" style={buttonStyle(control.isPending||validation.isPending||status.isFetching)} disabled={control.isPending||validation.isPending||status.isFetching} onClick={refresh}>{status.isFetching?'Refreshing…':'Refresh'}</button>
    </div>
    {stopWithoutStatus&&<p>Worker status is unavailable. You may still request paper shutdown; refresh to verify finalization. Starting a new run remains blocked.</p>}
    {switchingAccount&&<p role="alert">The active account changed. Stop the previous paper worker before starting another. Previous-account runtime details are hidden.</p>}
    {data&&!data.configured&&!switchingAccount&&<p>Server research configuration or active account is not ready.</p>}
    {data?.provisioning&&<section aria-label="Server provisioning" style={panel}>
      <h3 style={{fontSize:14,margin:'0 0 8px'}}>Server provisioning</h3>
      {([['Paper configuration',data.provisioning.config],['Paper journal',data.provisioning.db],['Research declaration',data.provisioning.validation]] as const).map(([label,state])=><div key={label} style={{display:'flex',justifyContent:'space-between',gap:8,flexWrap:'wrap',padding:'5px 0'}}><span>{label}</span><strong style={{color:state==='PRESENT'?k.text:k.dim}}>{state.replaceAll('_',' ')}</strong></div>)}
      <p style={{color:k.dim,marginBottom:0}}>Presence does not certify valid settings or complete evidence. The server operator must provision missing files; historical journals must be preserved.</p>
    </section>}
    {data&&!running&&!switchingAccount&&startBlockers.length>0&&<section aria-label="Paper worker prerequisites" style={{border:'1px solid '+k.border,padding:8,marginBottom:8}}><strong>Paper start prerequisites</strong><ul style={{margin:'6px 0',paddingInlineStart:18}}>{startBlockers.map(reason=><li key={reason}>{({OWNER_PROVISIONING_REQUIRED:'Apex paper configuration must be provisioned for your Sterling account. Contact the operator; no administrator role is required.',ACTIVE_ACCOUNT_REQUIRED:'Select an active broker account',CONFIGURATION_NOT_READY:'Server research configuration missing or invalid',CONFIGURED_ACCOUNT_MISMATCH:'Active account does not match the server research configuration',ACTIVE_ACCOUNT_CHANGED:'Active account changed during inspection',LIVE_MARKET_DATA_ACCOUNT_REQUIRED:'A connected market-data broker account is required',BROKER_DISCONNECTED:'Broker account is disconnected',CONTINUOUS_MARKET_SESSION_REQUIRED:'Waiting for a continuous market session',CAPTURE_WINDOW_ENDED:'Today’s paper observation window has ended',STALE_SESSION_CONFIGURATION:'Server instrument/session configuration is out of date',PAPER_WORKER_ACTIVE:'An existing paper worker is still active',PREVIOUS_ACCOUNT_WORKER_ACTIVE:'Stop the previous account’s paper worker',PAPER_WORKER_TRANSITION_IN_PROGRESS:'Worker startup or finalization is in progress',VALIDATION_IN_PROGRESS:'Research validation is in progress'} as Record<string,string>)[reason]??reason.replaceAll('_',' ')}</li>)}</ul></section>}
    {data&&marketPhase==='closed'&&<p style={{color:k.dim}}>Market closed. No fresh continuous-session opportunity is expected.</p>}
    {data?.error&&<p role="alert">Worker error: {data.error}</p>}
    {reportUnavailable&&data&&<p style={{color:k.dim}}>Recorded evidence could not be retrieved. Current worker status is shown independently.</p>}
    {(status.isError||control.isError)&&<p role="alert">Apex request failed: {String((control.error||status.error)?.message??'Unknown error')}</p>}
    {data?.capture?.started&&<section aria-label="Real-time quote capture" style={panel}>
      <h3 style={{fontSize:14,margin:'0 0 8px'}}>Real-time quote capture</h3>
      <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(min(100%,120px),1fr))',gap:8}}>
        {[
          ['Subscribed tokens',data.capture.token_count],
          ['Capture sequence',data.capture.sequence],
          ['Buffered frames',data.capture.buffered],
          ['Dropped frames',data.capture.dropped],
          ['Invalid frames',data.capture.invalid],
          ['Connection epoch',data.capture.epoch],
        ].map(([label,value])=><div key={label}><div style={{color:k.dim}}>{label}</div><strong>{value??'—'}</strong></div>)}
      </div>
      <p style={{color:k.dim,marginBottom:0}}>Received capture telemetry, not complete exchange coverage. A connected feed alone does not establish a fresh actionable signal.</p>
    </section>}
    <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(min(100%,140px),1fr))',gap:8,marginBottom:12}}>
      {cards.map(([label,value])=><div key={label} style={{border:'1px solid '+k.border,borderRadius:10,padding:10,minWidth:0,overflowWrap:'anywhere'}}><div style={{color:k.dim,fontSize:11}}>{label}</div><strong style={{fontSize:16}}>{value}</strong></div>)}
    </div>
    <section aria-label="Decision and execution journal" style={panel}>
      <h3 style={{fontSize:14,margin:'0 0 8px'}}>Decision &amp; execution journal</h3>
      {visibleReport?.recent_events.map((e,i)=><article key={e.kind+':'+e.signal_sequence+':'+e.token+':'+i} style={{borderTop:'1px solid '+k.border,padding:'10px 0',minWidth:0}}>
        <div style={{display:'flex',justifyContent:'space-between',gap:8,flexWrap:'wrap'}}>
          <strong style={{overflowWrap:'anywhere'}}>{e.symbol??e.token}</strong>
          <span style={{color:k.dim,overflowWrap:'anywhere'}}>{eventStatus(e).replaceAll('_',' ')}</span>
        </div>
        <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(min(100%,100px),1fr))',gap:8,marginTop:8}}>
          {[
            ['Entry / cap',e.entry??e.entry_cap??'—'],
            ['Exit / target',e.exit??e.target??'—'],
            ['Net P&L',money(e.net_inr)],
          ].map(([label,value])=><div key={label}><div style={{color:k.dim,fontSize:11}}>{label}</div><strong>{value}</strong></div>)}
        </div>
        {e.reason&&<div style={{color:k.dim,marginTop:6,overflowWrap:'anywhere'}}>Reason: {e.reason.replaceAll('_',' ')}</div>}
      </article>)}
      {visibleReport&&!visibleReport.recent_events.length&&<p style={{color:k.dim}}>{visibleReport.history_state==='JOURNAL_UNAVAILABLE'?'Research journal unavailable. No historical signal count established.':visibleReport.history_state==='NO_RECORDED_RUN'?'No recorded paper run for the active account.':visibleReport.recorded_frames===null?'Recorded evidence unavailable.':'No recorded decisions in this run.'}</p>}
      {!visibleReport&&<p style={{color:k.dim}}>{data&&!data.account_scope?'Select an active broker account to inspect its journal.':report.isFetching?'Retrieving recorded decisions…':'Decision journal unavailable until an authorized, matching report is retrieved.'}</p>}
    </section>
    {rt?.session_capital&&<section aria-label="Paper capital accounting" style={panel}>
      <h3 style={{fontSize:13,margin:'0 0 8px'}}>Paper capital · {rt.session_capital.prior_sessions} prior sessions</h3>
      <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(min(100%,110px),1fr))',gap:8}}>
        {[
          ['Initial experiment budget',money(rt.session_capital.initial_inr)],
          ['Carried realized P&L',money(rt.session_capital.prior_net_inr)],
          ['Opening session capital',money(rt.session_capital.opening_inr)],
          ['Effective daily loss limit',money(rt.session_capital.daily_loss_limit_inr)]
        ].map(([label,value])=><div key={label}><div style={{color:k.dim}}>{label}</div><strong>{value}</strong></div>)}
      </div>
      <p style={{color:k.dim,marginBottom:0}}>Persisted opening values, not current free capital or broker balance. Cumulative gains cannot increase the initial budget. Reserved exposure and current-session losses reduce admission capacity separately.</p>
    </section>}
    {rt&&<section aria-label="Paper position management" style={panel}>
      <h3 style={{fontSize:13,margin:'0 0 8px'}}>Paper position management</h3>
      {rt.positions?.length?rt.positions.map(p=><article key={p.token+':'+p.signal_sequence} style={{border:'1px solid '+k.border,padding:9,marginBottom:8}}>
        <div style={{display:'flex',justifyContent:'space-between',flexWrap:'wrap',gap:8}}><strong>{p.symbol}</strong><span>{p.phase.replaceAll('_',' ')}</span></div>
        <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(min(100%,100px),1fr))',gap:8,marginTop:8}}>
          {[
            ['Entry / cap',p.entry??p.entry_cap],['Observed bid',p.last_bid],
            ['High-water mark',p.high_water],['Desired stop',p.desired_stop],
            ['Gross target',p.target],['Trail distance',p.trail_distance],
            ['Net-point floor',p.net_point_floor]
          ].map(([label,value])=><div key={label}><div style={{color:k.dim}}>{label}</div><strong>{value??'—'}</strong></div>)}
        </div>
        <p style={{color:k.dim,marginBottom:0}}>Latest decision: {p.reason?.replaceAll('_',' ')??'Waiting for entry observation'}</p>
      </article>):<p style={{color:k.dim}}>No active simulated position.</p>}
      <p style={{color:k.dim,marginBottom:0}}>Stops are desired research levels, not broker orders. Unresolved reservations may remain after a path ends.</p>
    </section>}
    {rt?.ranking&&<section aria-label="Recent opportunity ranking" style={panel}>
      <h3 style={{fontSize:13,margin:'0 0 8px'}}>Recent eligible candidates · {rt.ranking.window_ms} ms window</h3>
      {rt.ranking.recent_candidates.map((r,i)=><div key={r.token} style={{display:'flex',justifyContent:'space-between',gap:8,padding:'4px 0'}}><span>{i+1}. {r.symbol}</span><span>{Number(r.score).toFixed(2)} /s · {r.age_ms} ms</span></div>)}
      {!rt.ranking.recent_candidates.length&&<p>No recent eligible candidates.</p>}
      <p style={{color:k.dim,marginBottom:0}}>Velocity / executable friction, not a probability. Ages relative to latest processed capture, not wall clock. Only the current top-ranked observation may enter; portfolio checks still apply.</p>
    </section>}
    {rt&&<section aria-label="Strategy decision diagnostics" style={panel}>
      <h3 style={{fontSize:13,margin:'0 0 8px'}}>Decision intelligence · paper mode</h3>
      {rt.regime?<div style={{border:'1px solid '+k.border,padding:8,marginBottom:8}}>
        <strong>Underlying regime filter · {rt.regime.window} paired observations</strong>
        {Object.entries(rt.regime.observations).map(([state,count])=><div key={state} style={{display:'flex',justifyContent:'space-between'}}><span>{state}</span><strong>{count}</strong></div>)}
        <p style={{color:k.dim}}>Contract-sampled underlying states, not broad market breadth. Only direction-aligned trends permit new entries; exits remain independent.</p>
      </div>:<p style={{color:k.dim}}>Underlying regime filter off.</p>}
      {rt.paper_probability?<div style={{border:'1px solid '+k.border,padding:8,marginBottom:8}}>
        <strong>Frozen paper probability gate</strong>
        <p>Evidence through {rt.paper_probability.last_evidence_day} · Expires {rt.paper_probability.expires} · Threshold {Number(rt.paper_probability.floor)*100}%</p>
        {['CE','PE'].map(side=><div key={side}>{side}: {(Number(rt.paper_probability!.side_probability[side])*100).toFixed(1)}% · {rt.paper_probability!.side_known[side]} known training labels</div>)}
        <details><summary>Model provenance</summary><code style={{overflowWrap:'anywhere'}}>{rt.paper_probability.plan_digest}</code><p style={{overflowWrap:'anywhere'}}>{rt.paper_probability.source_fingerprint}</p></details>
        <p style={{color:k.dim}}>Descriptive target observation estimates, not calibrated fill or profit probabilities. Paper only.</p>
      </div>:<p style={{color:k.dim}}>Probability gate off.</p>}
      <p style={{margin:'0 0 8px'}}>Exit policy: {rt.policy?.mode.replaceAll('_',' ')??'Unknown'} · Net-point protection: {rt.policy?.protect_net_point?'Requested when feasible':'Off'} · Exhaustion veto: {rt.policy?.max_deceleration!=null?rt.policy.max_deceleration+' pts/s²':'Off'}</p>
      {([
        ['Entry and capture diagnostics',rt.diagnostics],
        ['Terminal execution reasons',rt.exit_reasons]
      ] as const).map(([label,counts])=><div key={label} style={{marginTop:8}}>
        <div style={{color:k.dim}}>{label}</div>
        {counts&&Object.keys(counts).length?Object.entries(counts).sort((a,b)=>b[1]-a[1]).map(([reason,count])=><div key={reason} style={{display:'flex',justifyContent:'space-between',gap:8,padding:'4px 0'}}><span style={{overflowWrap:'anywhere'}}>{reason.replaceAll('_',' ')}</span><strong>{count}</strong></div>):<p style={{color:k.dim}}>No observations recorded.</p>}
      </div>)}
      <p style={{color:k.dim,marginBottom:0}}>Diagnostics count observations, not unique trades; one rejected observation may have multiple reasons. Desired protection is not a guaranteed fill.</p>
    </section>}
    {visibleReport?.evidence&&<section aria-label="Economic evidence" style={panel}>
      <h3 style={{fontSize:13,margin:'0 0 8px'}}>Economic evidence · uncalibrated</h3>
      <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(min(100%,110px),1fr))',gap:8}}>
      {[
        ['Closed',visibleReport.evidence.closed],['No fill',visibleReport.evidence.no_fill],
        ['Unresolved',visibleReport.evidence.unresolved],['Captured ≥1 point',visibleReport.evidence.one_point_closed],
        ['Net profitable',visibleReport.evidence.profitable_closed],
        ['Observed net P&L',money(visibleReport.evidence.net_observed_inr)],
        ['Net per signal',money(visibleReport.evidence.observed_net_per_signal_inr)],
        ['Capture-rate bounds',percent(visibleReport.evidence.point_capture_lower)+' – '+percent(visibleReport.evidence.point_capture_upper)]
      ].map(([label,value])=><div key={label}><div style={{color:k.dim}}>{label}</div><strong>{value}</strong></div>)}
      </div><p style={{color:k.dim,marginBottom:0}}>Unresolved paths remain in the denominator; observed net P&amp;L excludes unknown outcomes. Capture-rate bounds are not confidence intervals. Live execution not eligible.</p>
    </section>}
    {visibleReport?.capture_coverage&&<section aria-label="Research integrity" style={panel}>
      <h3 style={{fontSize:13,margin:'0 0 8px'}}>Research integrity</h3>
      <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(min(100%,100px),1fr))',gap:8}}>
        {[
          ['Admitted frames',visibleReport.capture_coverage.admitted_frames],
          ['Unknown admission',visibleReport.capture_coverage.unknown_admission],
          ['Sequence gaps',visibleReport.capture_coverage.internal_sequence_gaps]
        ].map(([label,value])=><div key={label}><div style={{color:k.dim}}>{label}</div><strong>{value}</strong></div>)}
      </div>
      {visibleReport.provenance?<details style={{marginTop:8}}>
        <summary>Experiment identity · {visibleReport.provenance.recorded_at_creation?'Recorded':'Reconstructed from legacy configuration'}</summary>
        <p style={{overflowWrap:'anywhere'}}>Experiment: {visibleReport.provenance.experiment_id}</p>
        <code style={{overflowWrap:'anywhere'}}>{visibleReport.provenance.fingerprint}</code>
      </details>:<p style={{color:k.dim}}>No declared experiment identity.</p>}
      <p style={{color:k.dim,marginBottom:0}}>Configuration identity does not prove code identity or complete exchange coverage.</p>
    </section>}
    <section aria-label="Frozen research validation" style={panel}>
      <div style={{display:'flex',alignItems:'center',justifyContent:'space-between',gap:8,flexWrap:'wrap'}}>
        <h3 style={{fontSize:13,margin:0}}>Research command center · offline comparison</h3>
        <button type="button" style={buttonStyle(evaluationDisabled)} disabled={evaluationDisabled} onClick={()=>validation.mutate()}>{validation.isPending?'Evaluating…':'Evaluate frozen plan'}</button>
      </div>
      <p style={{color:k.dim}}>Uses the server-declared plan and closed account-scoped runs. Stop the worker before evaluation. No model activation or order submission.</p>
      {validation.isError&&<p role="alert">Validation request failed. No result established.</p>}
      {validation.isPending&&<p role="status">Reconstructing recorded evidence…</p>}
      {validationResult&&!validation.isPending&&<div>
        <p role="status"><strong>{validationResult.status.replaceAll('_',' ')}</strong></p>
        {validationResult.holdout_sessions?.length?<p>Holdout: {validationResult.holdout_sessions.join(', ')}</p>:null}
        {validationResult.portfolios?.length?<div style={{overflowX:'auto'}}><table style={{width:'100%',borderCollapse:'collapse',whiteSpace:'nowrap'}}>
          <thead><tr>{['Policy','Net (complete)','Observed net','Drawdown','Admissions','Unresolved','Sessions'].map(v=><th key={v} scope="col" style={cell}>{v}</th>)}</tr></thead>
          <tbody>{validationResult.portfolios.map(p=><tr key={p.label}><th scope="row" style={cell}>{p.label}</th><td style={cell}>{money(p.complete_net_inr)}</td><td style={cell}>{money(p.observed_net_inr)}</td><td style={cell}>{money(p.realized_drawdown_inr)}</td><td style={cell}>{p.admissions}</td><td style={cell}>{p.unresolved}</td><td style={cell}>{p.sessions} ({p.zero_opportunity_sessions} empty)</td></tr>)}</tbody>
        </table></div>:null}
        {validationResult.failures.length>0&&<ul>{validationResult.failures.map((v,i)=><li key={v+':'+i}>{v.replaceAll('_',' ')}</li>)}</ul>}
        {validationResult.capture_coverage?.length?<details><summary>Recorded capture coverage</summary>{validationResult.capture_coverage.map(c=><p key={c.session}>{c.session}: {c.admitted_frames} admitted / {c.recorded_frames} recorded · {c.observed_disconnects??'Unknown'} observed disconnects{c.window_coverage_matched? ` · ${c.window_start}–${c.window_end} IST · Entry cutoff ${c.entry_end} · Max gap ${c.max_observed_gap_ms} ms`:''}</p>)}</details>:null}
        {validationResult.plan_digest&&<details><summary>Frozen plan and experiment provenance</summary><p style={{overflowWrap:'anywhere'}}>{validationResult.plan_digest}</p><p style={{overflowWrap:'anywhere'}}>{validationResult.experiment_fingerprint}</p></details>}
        <p style={{color:k.dim}}>A descriptive pass is not calibrated probability, proof of profitability, or live eligibility. Incomplete net is displayed as unavailable, not zero.</p>
      </div>}
      {!forbidden&&!validationResult&&!validation.isPending&&!validation.isError&&<p style={{color:k.dim}}>No validation result for the current account.</p>}
    </section>
    <p style={{color:k.dim,fontSize:11,lineHeight:1.5}}>One premium point is a research milestone, not a guaranteed fill or profit ceiling. Results include modeled costs and latency; live order submission is unavailable.</p>
  </section>;
}
