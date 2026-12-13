#!/usr/bin/env node
// Read-only GitHub snapshot collector for MAIN Sterling. No tokens are logged.
import fs from 'node:fs/promises';
import path from 'node:path';
import { execFileSync } from 'node:child_process';

const REPO = 'nageshmadaram/sterling';
const TARGET_PRS = [567, 568];
const outputDir = path.resolve(import.meta.dirname, '../evidence');
function gh(route) {
  try {
    return JSON.parse(execFileSync('gh', ['api', route], {
      encoding:'utf8', stdio:['ignore','pipe','pipe'],
      timeout:30_000, maxBuffer:8*1024*1024
    }));
  } catch {
    throw new Error('GitHub API read failed (check InstaBox GitHub auth/permissions/network); no credentials printed');
  }
}
try {
  execFileSync('gh', ['auth','status'], {stdio:'ignore', timeout:10_000});
} catch {
  console.error('BLOCKED: InstaBox GitHub CLI authentication required. Use gh auth login in InstaBox; do not paste tokens.');
  process.exit(2);
}
const ref=gh(`repos/${REPO}/git/ref/heads/main`);
const mainSha=ref?.object?.sha;
if(!/^[a-f0-9]{40}$/.test(mainSha||'')) throw new Error('Invalid main SHA from GitHub');
const prs=[];
for(const number of TARGET_PRS) {
  const pr=gh(`repos/${REPO}/pulls/${number}`);
  if(pr?.number!==number || pr?.base?.repo?.full_name!==REPO || pr?.head?.repo?.full_name!==REPO)
    throw new Error(`Unexpected repository identity for PR #${number}`);
  const head=pr.head.sha;
  if(!/^[a-f0-9]{40}$/.test(head||'')) throw new Error('Invalid PR head SHA');
  const page=gh(`repos/${REPO}/actions/runs?head_sha=${head}&per_page=100`);
  const matching=(page.workflow_runs||[]).filter(r=>r.head_sha===head);
  const runs=[];
  for(const run of matching.slice(0,30)) {
    const jobsPage=gh(`repos/${REPO}/actions/runs/${run.id}/jobs?per_page=100`);
    const jobs=(jobsPage.jobs||[]).map(j=>({
      id:j.id, name:j.name, status:j.status, conclusion:j.conclusion,
      startedAt:j.started_at??null, completedAt:j.completed_at??null,
      steps:(j.steps||[]).map(s=>({
        name:s.name, number:s.number,status:s.status, conclusion:s.conclusion,
        startedAt:s.started_at??null, completedAt:s.completed_at??null
      }))
    }));
    runs.push({
      id:run.id, name:run.name, status:run.status,conclusion:run.conclusion,
      headSha:run.head_sha,jobs, jobsPageComplete:(jobsPage.total_count??jobs.length)<=jobs.length
    });
  }
  prs.push({
    number:pr.number,title:pr.title,state:pr.state,draft:pr.draft,merged:!!pr.merged_at,
    headSha:head,base:pr.base.ref,baseSha:pr.base.sha,
    url:pr.html_url,workflowRuns:runs,
    runsPageComplete:(page.total_count??matching.length)<=matching.length && matching.length<=30
  });
}
const evidence={
  schema:'sterling-main-only-source-evidence-v1',
  generatedAt:new Date().toISOString(),
  repository:REPO,
  source:'authenticated InstaBox gh CLI, GitHub REST read-only',
  mainSha,prs,
  requiredChecks:'UNVERIFIED',travis:'UNVERIFIED',
  localSourceTest:'UNVERIFIED',deployStatus:'UNVERIFIED',
  liveTradingAuthorized:false, releaseAuthorized:false
};
await fs.mkdir(outputDir,{recursive:true});
await fs.writeFile(path.join(outputDir,'git-current.json'),JSON.stringify(evidence,null,2)+'\n',{mode:0o600});
console.log('Sterling main snapshot refreshed (read-only)');
console.log('main:',mainSha);
for(const pr of prs) {
 console.log('PR #'+pr.number,pr.headSha,'workflow runs:',pr.workflowRuns.length,
   'job steps evidence:',pr.workflowRuns.reduce((n,r)=>n+r.jobs.filter(j=>j.steps.length>0).length,0));
}
console.log('Release decision not granted; run npm run audit and independent gates.');
