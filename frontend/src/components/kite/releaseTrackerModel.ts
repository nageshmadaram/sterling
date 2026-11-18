import type {FailureClass, ReleaseEvidence, ReleaseState} from './releaseControlModel';

/** Classification reports only provider evidence. It is not a diagnosis of the root cause. */
export const FAILURE_LABELS: Record<FailureClass,string> = {
 'infrastructure/billing':'Infrastructure: billing',
 'infrastructure/payment':'Infrastructure: payment',
 'infrastructure/spending-limit':'Infrastructure: spending limit',
 'infrastructure/billing-or-spending':'Infrastructure: payment or spending limit (ambiguous)',
 'infrastructure/no-runner':'Infrastructure: no runner',
 'environment':'Environment / dependency',
 'application-test':'Application test assertion',
 'test-step-failed':'Test step failed (cause unknown)',
 'unclassified':'Unclassified; inspect provider log',
};
export type EvidenceItem = {name:string;provider:'GitHub Actions'|'GitHub check'|'Travis / commit status';
 outcome:string;classification:FailureClass;detail:string;url:string|null};
const failed=(value:string|null|undefined)=>['failure','error','timed_out','startup_failure','action_required'].includes(value||'');
export function ciFailures(evidence:ReleaseEvidence):EvidenceItem[]{
 const rows:EvidenceItem[]=[];
 for(const flow of evidence.workflows){
  if(failed(flow.conclusion) && flow.jobs.length===0)
   rows.push({name:flow.name,provider:'GitHub Actions',outcome:flow.conclusion||'unknown',
    classification:flow.classification,detail:'No jobs enumerated; failure cause not proven',url:flow.url});
  for(const job of flow.jobs)if(failed(job.conclusion)){
   const failing=job.steps.filter(s=>failed(s.conclusion)).map(s=>s.name+' ('+s.conclusion+')');
   rows.push({name:flow.name+' / '+job.name,provider:'GitHub Actions',
    outcome:job.conclusion||'unknown',classification:job.classification,
    detail:failing.length?'Failed steps: '+failing.join(', '):'No failed step reported; runner / job log inspection needed',
    url:job.url||flow.url});
  }
 }
 for(const c of evidence.check_runs)if(failed(c.conclusion))
  rows.push({name:c.name,provider:'GitHub check',outcome:c.conclusion||'unknown',
   classification:c.classification,detail:[c.title,c.summary,...c.annotations.map(a=>a.path+(a.line?':'+a.line:'')+' '+a.message)].filter(Boolean).join(' · ').slice(0,1000)||'No diagnostic from provider',url:c.url});
 for(const s of evidence.commit_statuses)if(failed(s.status))
  rows.push({name:s.name,provider:/travis/i.test(s.name+' '+(s.url||''))?'Travis / commit status':'GitHub check',
   outcome:s.status,classification:s.classification||'unclassified',detail:s.description||'Provider did not supply a failure reason',url:s.url});
 return rows;
}
export type SourceStamp={sha:string;ci:string;observed:string};
export function sourceStamp(evidence:ReleaseEvidence):SourceStamp{
 const ci=[
  ...evidence.workflows.map(w=>w.id+':'+w.status+':'+w.conclusion+':'+w.jobs.map(j=>j.name+':'+j.conclusion).join(',')),
  ...evidence.check_runs.map(c=>c.name+':'+c.conclusion),
  ...evidence.commit_statuses.map(c=>c.name+':'+c.status),
 ].sort().join('|');
 return {sha:evidence.head_sha,ci,observed:evidence.fetched_at};
}
export function stampChange(previous:SourceStamp|null,current:SourceStamp):string|null{
 if(!previous)return null;
 const changes:string[]=[];
 if(previous.sha!==current.sha)changes.push('HEAD '+previous.sha.slice(0,12)+' -> '+current.sha.slice(0,12));
 if(previous.ci!==current.ci)changes.push('CI status / job results changed');
 return changes.length?changes.join(' · '):null;
}
export type Requirement={id:string;area:string;title:string;proof:string;priority:'P0'|'P1'};
/** These rows are requirements, not retrospective claims of completion. */
export const EVIDENCE_REQUIREMENTS:readonly Requirement[]=[
 {id:'authorization',area:'Security',title:'MFA, reset, recovery, backup codes and authorization',proof:'Independent authenticated / unauthenticated route and role tests, exact backend SHA',priority:'P0'},
 {id:'login',area:'Security',title:'Only login is publicly reachable',proof:'Enumerated paths, denied API/asset probes and fresh penetration-test report',priority:'P0'},
 {id:'backup',area:'Recovery',title:'Backup coverage and isolated restore',proof:'Immutable manifest, row counts, integrity test and dated restore transcript',priority:'P0'},
 {id:'rollback',area:'Release',title:'Rollback / compatibility rehearsal',proof:'Exact frontend/back-end SHA pair, rollback transcript, and manager receipt',priority:'P0'},
 {id:'mobile',area:'UX',title:'Mobile and SuperTrend acceptance',proof:'Device/browser matrix, screenshots, keyboard and accessibility results',priority:'P1'},
 {id:'media',area:'UX',title:'Echo and Space TV acceptance',proof:'iPhone Safari fullscreen, dynamic lists, playback, EPG and cleanup cases',priority:'P1'},
 {id:'sell',area:'V2 Execution',title:'Canonical partial-remainder SELL and GTT protection',proof:'Offline tranche identity, fresh broker inventory evidence, UNKNOWN/replay/no-resend tests',priority:'P0'},
 {id:'tenant',area:'V2 Security',title:'Role / workspace and tenant isolation',proof:'Negative cross-workspace / role tests on exact V2 SHA',priority:'P0'},
 {id:'sqlite',area:'V2 Recovery',title:'Raw SQLite writes and reset-fence bypass audit',proof:'Complete write-site inventory and mutation negative tests',priority:'P0'},
 {id:'crossstore',area:'V2 Recovery',title:'Crash-safe cross-store and stale-fence recovery',proof:'Crash-injection, restart, replay and durable reconciliation evidence',priority:'P0'},
 {id:'broker',area:'V2 Safety',title:'Kite positions, protective GTT and stop handoff',proof:'Fresh authenticated broker reconciliation; no order placement',priority:'P0'},
 {id:'unknown',area:'V2 Safety',title:'UNKNOWN order and ambiguous-send recovery',proof:'Restart / timeout / duplicate suppression negative tests',priority:'P0'},
 {id:'risk',area:'V2 Safety',title:'Live-routing, SHADOW / SAFE_MODE and fail-closed gates',proof:'Independent gate inspection and broker exposure reconciliation',priority:'P0'},
 {id:'independent',area:'Governance',title:'Independent security and production approval',proof:'Dated reviewer identity, exact candidate SHA, signed review and authorization decision',priority:'P0'},
] as const;
export function requirementState(id:string,sourceState:ReleaseState='unverified'):ReleaseState{
 // A checked browser checkbox is never release or safety evidence.
 return sourceState==='stale'?'stale':'unverified';
}
