/** Conservative release-control state model: no checkbox or inferred event grants approval. */
import type {DeliverySnapshot} from './DeliveryFlowView';

export type ReleaseState='verified'|'stale'|'unverified'|'blocked';
export type FailureClass='infrastructure/no-runner'|'infrastructure/billing'|'infrastructure/payment'|'infrastructure/spending-limit'|'infrastructure/billing-or-spending'|'environment'|'test-step-failed'|'application-test'|'unclassified';
export type ReleaseStep={name:string;status:string;conclusion:string|null};
export type ReleaseJob={name:string;status:string;conclusion:string|null;runner_name:string;
  steps:ReleaseStep[];classification:FailureClass;url:string|null;started_at:string|null;completed_at:string|null};
export type ReleaseWorkflow={id:number;name:string;status:string;conclusion:string|null;
  created_at:string|null;updated_at:string|null;url:string|null;jobs:ReleaseJob[];
  jobs_complete:boolean;classification:FailureClass};
export type ReleaseCheck={name:string;status:string;conclusion:string|null;url:string|null;
  title:string;summary:string;classification:FailureClass;
  annotations:{path:string;line:number|null;message:string}[]};
export type ReleaseEvidence={repository:'nageshmadaram/sterling'|'nageshmadaram/sterling-v2';fetched_at:string;stale:boolean;
  main_sha:string;target:string;head_sha:string;complete:boolean;required_checks:string[]|null;
  rulesets_checked:boolean;ruleset_requires_review:boolean;merge_queue_required:boolean;
  pr:null|{number:number;draft:boolean;state:string;merged:boolean;mergeable:boolean|null;mergeable_state:string;
  updated_at:string|null;merged_at:string|null;merge_sha:string|null};
  workflows:ReleaseWorkflow[];check_runs:ReleaseCheck[];
  commit_statuses:{name:string;status:string;description:string;url:string|null;classification?:FailureClass}[]};
export type Gate={id:string;title:string;state:ReleaseState;reason:string;source:string};
const SHA=/^[a-f0-9]{40}$/i;
const terminal=(status:string,conclusion:string|null)=>status==='completed'&&conclusion==='success';
export const shortSha=(value:string|null|undefined)=>value?value.slice(0,12):'Unknown';
const obj=(value:unknown):value is Record<string,unknown>=>typeof value==='object'&&value!==null&&!Array.isArray(value);
const str=(value:unknown):value is string=>typeof value==='string';
const optionalStr=(value:unknown):value is string|null=>value===null||str(value);
const iso=(value:unknown):value is string=>str(value)&&Number.isFinite(Date.parse(value));
const optionalIso=(value:unknown):value is string|null=>value===null||iso(value);
const num=(value:unknown):value is number=>Number.isSafeInteger(value)&&Number(value)>=0;
const failureClass=(value:unknown):value is FailureClass=>
 value==='infrastructure/no-runner'||value==='infrastructure/billing'||value==='infrastructure/payment'||value==='infrastructure/spending-limit'||value==='infrastructure/billing-or-spending'||value==='environment'||value==='test-step-failed'||value==='application-test'||value==='unclassified';
const link=(value:unknown):value is string|null=>optionalStr(value); // Link rendering applies a separate allowlist.
const step=(value:unknown):value is ReleaseStep=>obj(value)&&str(value.name)&&str(value.status)&&optionalStr(value.conclusion);
const job=(value:unknown):value is ReleaseJob=>obj(value)&&str(value.name)&&str(value.status)&&optionalStr(value.conclusion)&&
 str(value.runner_name)&&optionalIso(value.started_at)&&optionalIso(value.completed_at)&&link(value.url)&&
 failureClass(value.classification)&&Array.isArray(value.steps)&&value.steps.length<=100&&value.steps.every(step);
const workflow=(value:unknown):value is ReleaseWorkflow=>obj(value)&&num(value.id)&&str(value.name)&&str(value.status)&&
 optionalStr(value.conclusion)&&optionalIso(value.created_at)&&optionalIso(value.updated_at)&&link(value.url)&&
 typeof value.jobs_complete==='boolean'&&failureClass(value.classification)&&
 Array.isArray(value.jobs)&&value.jobs.length<=100&&value.jobs.every(job);
const annotation=(value:unknown)=>obj(value)&&str(value.path)&&
 (value.line===null||num(value.line))&&str(value.message);
const check=(value:unknown):value is ReleaseCheck=>obj(value)&&str(value.name)&&str(value.status)&&
 optionalStr(value.conclusion)&&link(value.url)&&str(value.title)&&str(value.summary)&&
 failureClass(value.classification)&&Array.isArray(value.annotations)&&value.annotations.length<=20&&value.annotations.every(annotation);
const commitStatus=(value:unknown)=>obj(value)&&str(value.name)&&str(value.status)&&
 str(value.description)&&link(value.url)&&(value.classification===undefined||failureClass(value.classification));
const prInfo=(value:unknown):value is NonNullable<ReleaseEvidence['pr']>=>obj(value)&&num(value.number)&&Number(value.number)>0&&
 typeof value.draft==='boolean'&&str(value.state)&&typeof value.merged==='boolean'&&
 (value.mergeable===null||typeof value.mergeable==='boolean')&&str(value.mergeable_state)&&
 optionalIso(value.updated_at)&&optionalIso(value.merged_at)&&
 (value.merge_sha===null||str(value.merge_sha)&&SHA.test(value.merge_sha));
export function releaseEvidenceValid(value:unknown):value is ReleaseEvidence {
 if(!obj(value))return false;
 if(!['nageshmadaram/sterling','nageshmadaram/sterling-v2'].includes(String(value.repository))||!str(value.main_sha)||!SHA.test(value.main_sha)||
  !str(value.head_sha)||!SHA.test(value.head_sha)||!iso(value.fetched_at)||
  typeof value.stale!=='boolean'||typeof value.complete!=='boolean'||
  typeof value.rulesets_checked!=='boolean'||typeof value.ruleset_requires_review!=='boolean'||
  typeof value.merge_queue_required!=='boolean')return false;
 if(value.target==='main') {
  if(value.pr!==null||value.head_sha!==value.main_sha)return false;
 }else{
  const target=typeof value.target==='string'?/^pr:([1-9]\\d{0,9})$/.exec(value.target):null;
  if(!target||!prInfo(value.pr)||Number(target[1])!==value.pr.number)return false;
 }
 return (value.required_checks===null||Array.isArray(value.required_checks)&&
   value.required_checks.length<=100&&value.required_checks.every(str))&&
  Array.isArray(value.workflows)&&value.workflows.length<=10&&value.workflows.every(workflow)&&
  Array.isArray(value.check_runs)&&value.check_runs.length<=100&&value.check_runs.every(check)&&
  Array.isArray(value.commit_statuses)&&value.commit_statuses.length<=100&&value.commit_statuses.every(commitStatus);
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
 const billingOrSpending=evidence.check_runs.some(c=>
   c.conclusion==='failure'&&c.classification==='infrastructure/billing-or-spending')||
  evidence.commit_statuses.some(c=>c.status==='failure'&&c.classification==='infrastructure/billing-or-spending');
 const failed=evidence.workflows.some(w=>['failure','timed_out','startup_failure','action_required'].includes(w.conclusion||''))||
  evidence.check_runs.some(c=>['failure','timed_out','startup_failure','action_required'].includes(c.conclusion||''))||
  evidence.commit_statuses.some(c=>['failure','error'].includes(c.status));
 const checksClear=evidence.check_runs.every(c=>terminal(c.status,c.conclusion))&&
  evidence.commit_statuses.every(c=>c.status==='success');
 const ciSuccess=evidence.complete&&checksClear&&evidence.workflows.length>0&&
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
    evidence.pr.merged?'verified':evidence.pr.draft||evidence.pr.state!=='open'||evidence.pr.mergeable===false||
    evidence.merge_queue_required?'blocked':'unverified',
    reason:!evidence.pr?'Selected commit is already on main; this is not production approval.':
     evidence.pr.merged?'Source is merged only; no deployment or approval inferred.':
     evidence.pr.draft?'Draft PR must remain unmerged.':
     evidence.pr.state!=='open'?'PR is not open.':
     evidence.pr.mergeable===false?'GitHub reports a merge blocker or conflict ('+evidence.pr.mergeable_state+').':
     evidence.merge_queue_required?'Direct merge is blocked by an active GitHub merge queue rule.':
     'Open PR: review, policy rules and current mergeability still require the existing admin-only merge preview.',
    source:'GitHub PR / merge preview'},
  {id:'ci',title:'CI workflows / jobs',state:stale?'stale':failed?'blocked':ciSuccess?'verified':unknown,
    reason:failed?(billingOrSpending?
       'Provider reports payment failure or spending-limit exhaustion as alternatives; affected jobs did not run, and application-test results are unknown.':
       'A provider recorded failure; jobs may not have started. Inspect annotations and logs before attributing the cause.'):
      ciSuccess?'All returned workflows and jobs succeeded with executed steps. Coverage is bounded.':
      'Workflow/job coverage or execution evidence is incomplete.',source:'Actions / statuses'},
  {id:'required',title:'Required checks / rulesets',state:stale?'stale':required===null?'unverified':
    !requiredOk?'blocked':evidence.rulesets_checked?'verified':'unverified',
    reason:required===null?'Branch protection unavailable; rulesets may also apply.':
     requiredOk?(evidence.rulesets_checked?
       `${required.length} required contexts satisfied; active branch rulesets also inspected.`:
       `${required.length} known contexts satisfied; active rulesets remain unverified.`):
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
 const classifications=[
  ...allJobs.map(j=>j.classification),
  ...(evidence?.workflows.map(w=>w.classification)||[]),
  ...(evidence?.check_runs.map(c=>c.classification)||[]),
  ...(evidence?.commit_statuses.map(c=>c.classification)||[]),
 ];
 if(classifications.includes('infrastructure/billing-or-spending'))
  actions.push('P0: In GitHub Billing & plans, determine whether failed account payments or the Actions spending limit stopped jobs; fix the confirmed account condition, then rerun exact-head CI.');
 else if(classifications.some(c=>c!==undefined&&['infrastructure/payment','infrastructure/spending-limit','infrastructure/billing'].includes(c)))
  actions.push('P0: Resolve the provider-diagnosed billing, payment or spending-limit restriction in the connected CI account; rerun exact-head jobs.');
 if(classifications.includes('infrastructure/no-runner'))
  actions.push('Check the provider runner pool / capacity; obtain started jobs before diagnosing application tests.');
 if(allJobs.some(j=>j.classification==='test-step-failed'))
  actions.push('Read the executed test-step log before attributing its failure to a test assertion or application code.');
 if(allJobs.some(j=>j.classification==='application-test')||
    evidence?.check_runs.some(c=>c.classification==='application-test'))
  actions.push('Reproduce the provider-documented assertion at this exact head, then fix only the confirmed defect.');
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
