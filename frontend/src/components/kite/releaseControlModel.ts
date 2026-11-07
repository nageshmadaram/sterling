/** Conservative release-control state model: no checkbox or inferred event grants approval. */
import type {DeliverySnapshot} from './DeliveryFlowView';

export type ReleaseState='verified'|'stale'|'unverified'|'blocked';
export type FailureClass='infrastructure/no-runner'|'application-test'|'unclassified';
export type ReleaseStep={name:string;status:string;conclusion:string|null};
export type ReleaseJob={name:string;status:string;conclusion:string|null;runner_name:string;
  steps:ReleaseStep[];classification:FailureClass;url:string|null;started_at:string|null;completed_at:string|null};
export type ReleaseWorkflow={id:number;name:string;status:string;conclusion:string|null;
  created_at:string|null;updated_at:string|null;url:string|null;jobs:ReleaseJob[];
  jobs_complete:boolean;classification:FailureClass};
export type ReleaseCheck={name:string;status:string;conclusion:string|null;url:string|null;
  title:string;summary:string;classification:FailureClass;
  annotations:{path:string;line:number|null;message:string}[]};
export type ReleaseEvidence={repository:'nageshmadaram/sterling';fetched_at:string;stale:boolean;
  main_sha:string;target:string;head_sha:string;complete:boolean;required_checks:string[]|null;
  pr:null|{number:number;draft:boolean;state:string;merged:boolean;mergeable:boolean|null;mergeable_state:string;
  updated_at:string|null;merged_at:string|null;merge_sha:string|null};
  workflows:ReleaseWorkflow[];check_runs:ReleaseCheck[];
  commit_statuses:{name:string;status:string;description:string;url:string|null}[]};
export type Gate={id:string;title:string;state:ReleaseState;reason:string;source:string};
const SHA=/^[a-f0-9]{40}$/i;
const terminal=(status:string,conclusion:string|null)=>status==='completed'&&conclusion==='success';
export const shortSha=(value:string|null|undefined)=>value?value.slice(0,12):'Unknown';
export function releaseEvidenceValid(value:unknown):value is ReleaseEvidence {
 if(!value||typeof value!=='object')return false;
 const x=value as Partial<ReleaseEvidence>;
 return x.repository==='nageshmadaram/sterling'&&SHA.test(x.main_sha||'')&&SHA.test(x.head_sha||'')&&
  typeof x.target==='string'&&typeof x.stale==='boolean'&&typeof x.complete==='boolean'&&
  !!x.fetched_at&&Number.isFinite(Date.parse(x.fetched_at))&&
  Array.isArray(x.workflows)&&Array.isArray(x.check_runs)&&Array.isArray(x.commit_statuses)&&
  (x.required_checks===null||Array.isArray(x.required_checks)&&x.required_checks.every(n=>typeof n==='string'))&&
  (x.pr===null||!!x.pr&&Number.isInteger(x.pr.number)&&typeof x.pr.draft==='boolean');
}
export function releaseSnapshotStale(evidence:ReleaseEvidence,observedAt:number,
  expectedSha:string|null|undefined,githubStale:boolean):boolean{
 return evidence.stale||githubStale||!Number.isFinite(observedAt)||
  observedAt-Date.parse(evidence.fetched_at)>120_000||
  observedAt<Date.parse(evidence.fetched_at)-15_000||
  (!!expectedSha&&expectedSha!==evidence.head_sha);
}
export function releaseGates(
 evidence:ReleaseEvidence|null,delivery:DeliverySnapshot|null,
 expectedSha:string|null|undefined,reportStale:boolean,observedAt=Date.now()
):Gate[]{
 const unavailable=(id:string,title:string,reason:string,source:string):Gate=>({id,title,state:'unverified',reason,source});
 if(!evidence)return [
  unavailable('head','Current head','Current SHA not resolved by release-control endpoint.','GitHub'),
  unavailable('merge','PR merge readiness','Current merge conflicts, draft state and review are unknown.','GitHub'),
  unavailable('ci','CI execution','Workflow/job evidence unavailable.','GitHub'),
  unavailable('required','Required checks','Policy cannot be verified.','GitHub'),
  unavailable('compat','Frontend/backend','Matching publisher proof unavailable.','Publisher'),
  unavailable('sites','Served-build identities / Cloudflare','No matching served-build identities observed.','Runtime'),
  ...manualGates(),
 ];
 const stale=releaseSnapshotStale(evidence,observedAt,expectedSha,reportStale);
 const unknown=stale?'stale':'unverified';
 const failed=evidence.workflows.some(w=>['failure','timed_out','startup_failure','action_required'].includes(w.conclusion||''))||
  evidence.check_runs.some(c=>['failure','timed_out','startup_failure','action_required'].includes(c.conclusion||''))||
  evidence.commit_statuses.some(c=>['failure','error'].includes(c.status));
 const ciSuccess=evidence.complete&&evidence.workflows.length>0&&
  evidence.workflows.every(w=>terminal(w.status,w.conclusion)&&w.jobs_complete&&
   w.jobs.length>0&&w.jobs.every(j=>terminal(j.status,j.conclusion)&&j.steps.length>0));
 const statuses=new Map<string,string>();
 for(const c of evidence.commit_statuses)if(!statuses.has(c.name))statuses.set(c.name,c.status);
 const required=evidence.required_checks;
 const requiredOk=required!==null&&required.every(name=>{
  const matches=evidence.check_runs.filter(c=>c.name===name);
  // An older success must never mask a newer failed rerun with the same context.
  return matches.length>0?matches.every(c=>terminal(c.status,c.conclusion)):statuses.get(name)==='success';
 });
 const proof=delivery?.runtime.compatibility_proof;
 const compat=!!delivery&&!!proof&&proof.status==='verified'&&proof.frontend_sha===evidence.head_sha&&
  proof.backend_sha===delivery.runtime.backend_sha&&
  Math.abs(observedAt-Date.parse(delivery.runtime.observed_at))<=45_000;
 const live=delivery?.runtime;
 const matching=!!live&&evidence.target==='main'&&live.sites.every(site=>site.verified&&site.sha===evidence.head_sha)&&
  Math.abs(observedAt-Date.parse(live.observed_at))<=45_000;
 return [
  {id:'head',title:'Current source identity',state:stale?'stale':'verified',
    reason:stale?'Evidence and inventory differ or have expired. Refresh before decisions.':`Resolved ${shortSha(evidence.head_sha)} for ${evidence.target}.`,source:'GitHub'},
  {id:'merge',title:'PR merge readiness',state:stale?'stale':!evidence.pr?'verified':
    evidence.pr.merged?'verified':evidence.pr.draft||evidence.pr.state!=='open'||evidence.pr.mergeable===false?'blocked':'unverified',
    reason:!evidence.pr?'Selected commit is already on main; this is not production approval.':
     evidence.pr.merged?'Source is merged only; no deployment or approval inferred.':
     evidence.pr.draft?'Draft PR must remain unmerged.':
     evidence.pr.state!=='open'?'PR is not open.':
     evidence.pr.mergeable===false?'GitHub reports a merge blocker or conflict ('+evidence.pr.mergeable_state+').':
     'Open PR: review, policy rules and current mergeability still require the existing admin-only merge preview.',
    source:'GitHub PR / merge preview'},
  {id:'ci',title:'CI workflows / jobs',state:stale?'stale':failed?'blocked':ciSuccess?'verified':unknown,
    reason:failed?'A provider recorded failure; inspect executed steps before classifying.':
      ciSuccess?'All returned workflows and jobs succeeded with executed steps. Coverage is bounded.':
      'Workflow/job coverage or execution evidence is incomplete.',source:'Actions / statuses'},
  {id:'required',title:'Required checks',state:stale?'stale':required===null?'unverified':requiredOk?'verified':'blocked',
    reason:required===null?'Branch protection unavailable; rulesets may also apply.':
     requiredOk?`${required.length} branch-protection contexts satisfied; additional rulesets unverified.`:
     'One or more reported required branch-protection contexts is not passing.',source:'Branch protection'},
  {id:'compat',title:'Frontend / backend compatibility',state:stale?'stale':compat?'verified':'unverified',
    reason:compat?'Exact-source proof matches the observed running backend.':'No fresh publisher proof for this exact source/backend pair.',source:'Publisher'},
  {id:'sites',title:'Local / dev / Cloudflare build identities',state:stale?'stale':matching?'verified':'unverified',
    reason:matching?'All three origins serve the selected main commit; deployment completion and approval are separate.':
      'Independent matching served-build identity missing or target is a PR, not the deployed main commit.',source:'Runtime probes'},
  ...manualGates(),
 ];
}
function manualGates():Gate[]{return [
 {id:'deploy',title:'Deployment completion and rollback proof',state:'unverified',
  reason:'No independent deployment receipt, rollback readiness or release approval is established by observed build IDs.',source:'Release operations'},
 {id:'mobile',title:'Mobile acceptance',state:'unverified',reason:'Real-device responsive, navigation and visual evidence required.',source:'Device QA'},
 {id:'media',title:'Media acceptance',state:'unverified',reason:'Echo / Space playback, navigation and audio-device evidence required.',source:'Media QA'},
 {id:'backup',title:'Backup / restore',state:'unverified',reason:'Timestamped restore rehearsal and integrity evidence required.',source:'Operations'},
 {id:'review',title:'Independent review',state:'unverified',reason:'Independent reviewer decision bound to exact SHA required.',source:'Review'},
 {id:'broker',title:'Live broker authorization',state:'blocked',reason:'NO-GO: broker routing unauthorized. SHADOW and fail-closed gates must remain active.',source:'Safety policy'},
];}
export function nextSafeActions(gates:Gate[],evidence:ReleaseEvidence|null){
 const actions:string[]=[];
 const get=(id:string)=>gates.find(g=>g.id===id);
 if(get('head')?.state!=='verified')actions.push('Refresh GitHub and resolve the exact current main or PR head SHA.');
 if(evidence?.pr?.draft)actions.push('Keep this draft PR unmerged; complete review and evidence separately.');
 if(evidence?.pr?.mergeable===false&&!evidence.pr.draft)
  actions.push('Resolve GitHub merge conflicts or out-of-date branch state; recheck the current head.');
 const allJobs=evidence?.workflows.flatMap(w=>w.jobs)||[];
 if(allJobs.some(j=>j.classification==='infrastructure/no-runner')||
    evidence?.workflows.some(w=>w.classification==='infrastructure/no-runner'))
  actions.push('Restore CI runner/billing/capacity; obtain executed jobs before diagnosing application tests.');
 if(allJobs.some(j=>j.classification==='application-test'))
  actions.push('Reproduce the named failing test step on the exact head; fix only that failure and rerun.');
 if(get('ci')?.state!=='verified')actions.push('Inspect incomplete Actions/Travis checks, exact failed steps and logs; rerun at the same head.');
 if(get('required')?.state!=='verified')actions.push('Read active branch rules and resolve every required check; never infer a waiver.');
 if(get('compat')?.state!=='verified')actions.push('Generate matching immutable-source or ancestry proof against the running backend without restarting it.');
 if(get('backup')?.state!=='verified')actions.push('Perform a read-safe backup and isolated restore rehearsal; attach timestamped evidence.');
 if(get('mobile')?.state!=='verified'||get('media')?.state!=='verified')
  actions.push('Validate phone layout, SuperTrend cards, Radio/TV playback and accessibility; retain evidence.');
 if(get('review')?.state!=='verified')actions.push('Obtain a separate independent review for this exact source SHA.');
 if(get('sites')?.state!=='verified')actions.push('After separate release authorization, compare served-build SHA at local, dev and Cloudflare; do not infer publication.');
 if(get('deploy')?.state!=='verified')actions.push('Obtain a separate deployment completion receipt and rollback evidence; dashboard observations cannot approve a release.');
 return actions.slice(0,7);
}
