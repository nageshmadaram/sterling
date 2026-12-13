export const SHA_RE = /^[0-9a-f]{40}$/;
const minutes = 60_000;
export function evaluateStepJob(job) {
  const steps = Array.isArray(job.steps) ? job.steps : [];
  if (job.status === 'queued' || job.status === 'in_progress') return 'PENDING';
  if (job.conclusion === 'skipped') return 'SKIPPED';
  if (job.conclusion === 'cancelled' && !steps.some(s=>s.startedAt)) return 'CANCELLED_WITHOUT_EXECUTION';
  if (!steps.length || !steps.some(s=>s.startedAt || s.status==='completed')) return 'NO_EXECUTED_STEP_EVIDENCE';
  if (steps.some(s=>s.conclusion==='failure')) return 'EXECUTED_FAILURE';
  if (job.conclusion === 'failure') return 'FAILED_WITHOUT_IDENTIFIED_STEP';
  if (job.conclusion === 'success' && steps.some(s=>s.conclusion==='success')) return 'EXECUTED_SUCCESS';
  return 'UNVERIFIED';
}
export function evaluateSnapshot(source, now=new Date()) {
  if (source.schema !== 'sterling-main-only-source-evidence-v1' || source.repository !== 'nageshmadaram/sterling')
    throw new Error('Refused: incorrect repository evidence');
  if (!SHA_RE.test(source.mainSha)) throw new Error('Invalid current main SHA');
  if (!Array.isArray(source.prs) || source.prs.length !== 2) throw new Error('Expected Phase 1/2 only');
  const observed = new Set(source.prs.map(x=>x.number));
  if (!observed.has(567) || !observed.has(568)) throw new Error('Missing Phase 1/2 snapshot');
  const time=Date.parse(source.generatedAt);
  if (!Number.isFinite(time)) throw new Error('Invalid snapshot time');
  const ageMs=now.getTime()-time;
  const fresh=ageMs>=0 && ageMs<=15*minutes;
  const output={
    schema:'sterling-main-instabox-audit-v1',generatedAt:now.toISOString(),
    sourceGeneratedAt:source.generatedAt,sourceAgeMinutes:Math.max(0,Math.round(ageMs/minutes)),
    sourceFresh:fresh,repository:source.repository,mainSha:source.mainSha,
    sourceCloneAvailable:false,productionApproved:false,liveTradingAuthorized:false,
    deploymentVerified:false,requiredCheckRulesVerified:false,
    prs:[]
  };
  for(const pr of source.prs){
    if(!SHA_RE.test(pr.headSha) || !SHA_RE.test(pr.baseSha)) throw new Error('Invalid PR SHA');
    const runs=(pr.workflowRuns||[]).filter(r=>r.headSha===pr.headSha);
    const jobs=runs.flatMap(r=>(r.jobs||[]).map(j=>({runId:r.id,runName:r.name,name:j.name,id:j.id,
       conclusion:j.conclusion,classification:evaluateStepJob(j)})));
    const count=classification=>jobs.filter(j=>j.classification===classification).length;
    const rawJobs=runs.flatMap(r=>r.jobs||[]);
    const emptyStepJobs=rawJobs.filter(j=>!Array.isArray(j.steps)||j.steps.length===0).length;
    const issues=[];
    if(!fresh) issues.push('Evidence snapshot stale; resolve all PR heads and runs again');
    if(pr.runsPageComplete===false || runs.some(r=>r.jobsPageComplete===false))
      issues.push('GitHub CI pagination incomplete; additional runs/jobs may be missing');
    if(pr.draft) issues.push('Draft PR remains unmerged');
    if(!runs.length) issues.push('No exact-SHA GitHub workflow evidence');
    if(emptyStepJobs) issues.push('GitHub reports '+emptyStepJobs+' jobs with zero steps; no test execution evidence for those jobs');
    if(count('EXECUTED_FAILURE')) issues.push('Application/infrastructure step failures require log-level diagnosis');
    if(!jobs.length) issues.push('No workflow job evidence');
    issues.push('This CI snapshot does not certify source-level acceptance; validate the isolated checkout separately');
    issues.push('Required branch rules, Travis, independent safety and deployment unverified');
    output.prs.push({number:pr.number,title:pr.title,draft:pr.draft,state:pr.state,
       headSha:pr.headSha,baseSha:pr.baseSha,headMatchesMain:pr.headSha===source.mainSha,
       evidenceRunCount:runs.length,evidenceJobCount:jobs.length,
       zeroStepJobCount:emptyStepJobs,
       noExecutedStepCount:count('NO_EXECUTED_STEP_EVIDENCE'),executedFailureCount:count('EXECUTED_FAILURE'),
       executedSuccessCount:count('EXECUTED_SUCCESS'),
       allJobs:jobs,blockingIssues:issues,releaseDecision:'NO_GO'});
  }
  return output;
}
