export function evaluateMain(snapshot, now=Date.now()) {
  if(snapshot?.schema!=="sterling-main-ci-v1" || snapshot.repository!=="nageshmadaram/sterling" || !/^[0-9a-f]{40}$/.test(snapshot.mainSha??"") || !Array.isArray(snapshot.runs)) throw Error("Invalid main evidence");
  const age=now-Date.parse(snapshot.generatedAt);
  const fresh=Number.isFinite(age)&&age>=0&&age<=900000;
  const issues=[];
  if(!fresh)issues.push("Evidence stale or future-dated");
  if(snapshot.complete!==true)issues.push("Incomplete CI enumeration or main changed during collection");
  if(!snapshot.runs.length)issues.push("No exact-main workflow runs");
  let jobs=0,executedSuccess=0,executedFailure=0,unverified=0;
  for(const run of snapshot.runs){
    if(run.headSha!==snapshot.mainSha || !Array.isArray(run.jobs))throw Error("Run does not match main SHA or malformed jobs");
    if(!run.jobs.length)issues.push("Workflow has no job evidence");
    if(run.status!=="completed" || run.conclusion!=="success")issues.push("Workflow not successful: "+run.id);
    for(const job of run.jobs){
      jobs++;
      const steps=Array.isArray(job.steps)?job.steps:[];
      if(steps.some(s=>s.conclusion==="failure"))executedFailure++;
      else if(job.status==="completed"&&job.conclusion==="success"&&steps.some(s=>s.status==="completed"&&s.conclusion==="success"))executedSuccess++;
      else unverified++;
    }
  }
  if(executedFailure||unverified||!jobs)issues.push("Missing or unsuccessful executed-job evidence");
  return {schema:"sterling-main-ci-audit-v1",mainSha:snapshot.mainSha,fresh,complete:snapshot.complete===true,jobs,executedSuccess,executedFailure,unverified,issues,ciEvidenceComplete:issues.length===0,productionApproved:false,liveTradingAuthorized:false,releaseDecision:"NO_GO"};
}
