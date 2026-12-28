import React,{useState} from 'react';
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query';
import {api} from '../../../utils/api';
import {ConfigNote,PanelCard,PanelSectionHeading} from '../config/ConfigPrimitives';

type PaperStatus={account_scope:string|null;phase:string;mode:'PAPER';live_execution:false;configured:boolean;transitioning?:boolean;validating?:boolean;start_blockers?:string[];provisioning?:Record<string,string>;runtime?:{signals:number;admissions:number;active_paths:number;net_inr:string;halted:boolean}|null};
type Evidence={signals:number;closed:number;no_fill:number;unresolved:number;abstained:number;one_point_closed:number;profitable_closed:number;net_observed_inr:string;observed_net_per_signal_inr:string|null;point_capture_lower:string|null;point_capture_upper:string|null;gross_observed_inr?:string|null;modeled_charges_inr?:string|null;realized_drawdown_inr?:string|null;closed_win_rate?:string|null;mean_closed_net_inr?:string|null;economic_coverage?:string;excursion_sample_count?:number;mean_observed_mae_points?:string|null;mean_observed_mfe_points?:string|null};
type PaperReport={account_scope:string|null;history_state:string;session_date?:string;state?:string;recorded_frames?:number|null;evidence?:Evidence;capture_coverage?:{admitted_frames:number;unknown_admission:number;internal_sequence_gaps:number;complete_exchange_coverage:false}};
type Validation={account_scope?:string|null;status:string;failures:string[];holdout_sessions?:string[];portfolios?:{label:string;closed:number;unresolved:number;observed_net_inr:string;complete_net_inr:string|null;realized_drawdown_inr:string}[];live_eligible:false};
const base='/api/v1/apex';
const words=(value:string)=>value.replaceAll('_',' ');
const denied=(e:unknown)=>[401,403].includes((e as {status?:number}|null)?.status??0);
const money=(value:string|null|undefined)=>value!=null&&value.trim()!==''&&Number.isFinite(Number(value))?Number(value).toLocaleString('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:2}):'—';
const pct=(value:string|null|undefined)=>value!=null&&value.trim()!==''&&Number.isFinite(Number(value))?(Number(value)*100).toFixed(1)+'%':'—';
const body:React.CSSProperties={padding:'0 18px 16px',display:'grid',gap:10,minWidth:0};
const metrics:React.CSSProperties={display:'grid',gridTemplateColumns:'minmax(0,1fr) auto',gap:8,margin:0};
function Metrics({rows}:{rows:[string,React.ReactNode][]}){return <dl style={metrics}>{rows.map(([label,value])=><React.Fragment key={label}><dt>{label}</dt><dd style={{margin:0,fontVariantNumeric:'tabular-nums',textAlign:'right'}}>{value??'—'}</dd></React.Fragment>)}</dl>}

/** Paper runs are separately provisioned experiments, not fills from the signal board. */
export function ApexPaperResearch({scope,scannerPaused}:{scope:string;scannerPaused:boolean}){
  const qc=useQueryClient();
  const [open,setOpen]=useState(false);
  const status=useQuery({queryKey:['apex-paper-status',scope],queryFn:({signal})=>api.get<PaperStatus>(base+'/status',{signal}),enabled:open,retry:false,gcTime:0,refetchOnMount:'always',refetchInterval:q=>denied(q.state.error)?false:5000});
  const s=open&&status.isSuccess&&status.isFetchedAfterMount&&!status.isError&&status.data.account_scope===scope&&status.data.mode==='PAPER'&&status.data.live_execution===false?status.data:undefined;
  const report=useQuery({queryKey:['apex-paper-report',scope],queryFn:({signal})=>api.get<PaperReport>(base+'/report',{signal}),enabled:open&&!!s,retry:false,gcTime:0,refetchOnMount:'always',refetchInterval:q=>denied(q.state.error)?false:10000});
  const saved=s&&report.isSuccess&&!report.isError&&report.data.account_scope===scope?report.data:undefined;
  const e=saved?.history_state==='RECORDED_RUN'?saved.evidence:undefined;
  const action=useMutation({mutationFn:(verb:'start'|'stop'|'validation')=>api.post<PaperStatus|Validation>(base+'/'+verb+'?account_scope='+encodeURIComponent(scope),{}),onSettled:()=>{void qc.invalidateQueries({queryKey:['apex-paper-status',scope]});void qc.invalidateQueries({queryKey:['apex-paper-report',scope]});void qc.invalidateQueries({queryKey:['apex-live-signals']});}});
  const validation=action.isSuccess&&action.variables==='validation'&&action.data.account_scope===scope&&'failures' in action.data?action.data:undefined;
  const canStart=!!s&&s.configured&&scannerPaused&&!['RUNNING','ACCOUNT_CHANGED'].includes(s.phase)&&Array.isArray(s.start_blockers)&&s.start_blockers.length===0&&!s.transitioning&&!s.validating&&!action.isPending;
  const canStop=!!s&&s.phase==='RUNNING'&&!s.transitioning&&!action.isPending;
  const canValidate=!!s&&s.configured&&s.phase!=='RUNNING'&&!s.transitioning&&!s.validating&&!action.isPending;
  return <details className="apx-disclosure" onToggle={event=>setOpen(event.currentTarget.open)}>
    <summary>Paper trading &amp; research</summary>
    {open&&<div aria-label="APEX paper research">
      <PanelCard>
        <PanelSectionHeading title="Paper experiment" description="Separately provisioned simulated execution. No broker orders."/>
        <div style={body}>
          {status.isError?<p role="alert">Paper status unavailable.</p>:!s?<p role="status">{status.isPending?'Loading paper status…':'Paper configuration or account scope unavailable.'}</p>:<>
            <Metrics rows={ [['Status',words(s.phase)],['Configured',s.configured?'Yes':'No'],['Simulated positions',s.runtime?.active_paths],['Admitted trades',s.runtime?.admissions],['Risk halted',s.runtime?s.runtime.halted?'Yes':'No':null]] }/>
            {s.provisioning&&<Metrics rows={Object.entries(s.provisioning).map(([key,value])=>[words(key),words(value)])}/>}
            {(s.start_blockers??[]).map(reason=><p key={reason} role="status">{words(reason)}</p>)}
          </>}
          {!scannerPaused&&<ConfigNote>Pause the quote-only scanner for this session before starting a paper experiment. Both use the same capture resource.</ConfigNote>}
          <div className="su-apex-paper-actions" style={{display:'flex',gap:8,flexWrap:'wrap'}}>
            <button type="button" disabled={!canStart} onClick={()=>action.mutate('start')}>Start paper experiment</button>
            <button type="button" disabled={!canStop} onClick={()=>action.mutate('stop')}>Stop paper experiment</button>
            <button type="button" disabled={!canValidate} onClick={()=>action.mutate('validation')}>Run research validation</button>
            <button type="button" onClick={()=>{action.reset();void status.refetch();if(s)void report.refetch();}}>Refresh paper evidence</button>
          </div>
          {action.isError&&<p role="alert">Paper request failed. Refresh before retrying.</p>}
        </div>
      </PanelCard>
      <PanelCard>
        <PanelSectionHeading title="Recorded paper performance" description="Latest account-scoped run, not the quote-only signal list."/>
        <div style={body}>
          {report.isError?<p role="alert">Recorded paper evidence unavailable.</p>:saved&&saved.history_state!=='RECORDED_RUN'?<p>{words(saved.history_state)}</p>:!e?<p>No verified paper-run metrics available.</p>:<>
            <p>{saved?.session_date??'Unknown session'} · {words(saved?.state??'UNKNOWN')}</p>
            <Metrics rows={ [['Paper signals',e.signals],['Closed simulations',e.closed],['Confirmed nonfills',e.no_fill],['Unresolved',e.unresolved],['Abstained',e.abstained],['Gross observed',money(e.gross_observed_inr)],['Modeled charges',money(e.modeled_charges_inr)],['Net observed (closed only)',e.closed?money(e.net_observed_inr):'—'],['Closed-trade win rate',pct(e.closed_win_rate)],['Mean closed net',money(e.mean_closed_net_inr)],['Net per signal (all outcomes resolved)',money(e.observed_net_per_signal_inr)],['Realized-only drawdown',money(e.realized_drawdown_inr)],['MAE sample count',e.excursion_sample_count],['Mean observed MAE (points)',e.mean_observed_mae_points],['Mean observed MFE (points)',e.mean_observed_mfe_points],['One-point capture bounds',e.point_capture_lower!=null&&e.point_capture_upper!=null?pct(e.point_capture_lower)+' – '+pct(e.point_capture_upper):'—'],['Recorded frames',saved?.recorded_frames],['Unknown frame admission',saved?.capture_coverage?.unknown_admission],['Sequence gaps',saved?.capture_coverage?.internal_sequence_gaps]] }/>
            <ConfigNote>Unresolved paths are not assigned a profit or loss. Realized drawdown excludes open or missing observations. MAE/MFE use recorded post-entry bid observations only; older runs may lack these fields. Complete exchange coverage is not established.</ConfigNote>
          </>}
        </div>
      </PanelCard>
      {validation&&<PanelCard><PanelSectionHeading title="Research validation" description="Descriptive holdout evidence; not live-trading approval."/><div style={body}>
        <p role="status">{words(validation.status)}</p>{validation.failures.map(reason=><p key={reason}>{words(reason)}</p>)}
        {validation.holdout_sessions&&<p>Holdout sessions: {validation.holdout_sessions.join(', ')||'None'}</p>}
        {validation.portfolios?.map(row=><div key={row.label}><strong>{row.label}</strong><Metrics rows={ [['Closed',row.closed],['Unresolved',row.unresolved],['Observed net',money(row.observed_net_inr)],['Complete net',money(row.complete_net_inr)],['Realized drawdown',money(row.realized_drawdown_inr)]] }/></div>)}
      </div></PanelCard>}
    </div>}
  </details>;
}
