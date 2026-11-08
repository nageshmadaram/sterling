import test from 'node:test';
import assert from 'node:assert/strict';
import { evaluateStepJob,evaluateSnapshot } from '../src/gates.mjs';

const SHA_A='a'.repeat(40),SHA_B='b'.repeat(40),SHA_C='c'.repeat(40);
function snapshot(when='2026-11-07T23:00:00.000Z') {
  return {schema:'sterling-main-only-source-evidence-v1',repository:'nageshmadaram/sterling',
    generatedAt:when,mainSha:SHA_A,prs:[567,568].map(number=>({number,
      title:'Draft',state:'open',draft:true,headSha:SHA_B,baseSha:SHA_A,workflowRuns:[{
      name:'CI',id:123,headSha:SHA_B,jobs:[{name:'backend',status:'completed',conclusion:'failure',steps:[]}]
  }]}))};
}
test('empty-steps GitHub failure is not an executed application failure',()=>{
 assert.equal(evaluateStepJob({status:'completed',conclusion:'failure',steps:[]}), 'NO_EXECUTED_STEP_EVIDENCE');
});
test('executed failure requires actual failing step',()=>{
 assert.equal(evaluateStepJob({status:'completed',conclusion:'failure',steps:[{name:'pytest',startedAt:'2026-11-07T23:01:00Z',conclusion:'failure'}]}),'EXECUTED_FAILURE');
});
test('cancelled without execution is separate from failure',()=>{
 assert.equal(evaluateStepJob({status:'completed',conclusion:'cancelled',steps:[]}), 'CANCELLED_WITHOUT_EXECUTION');
});
test('green job without steps cannot pass',()=>{
 assert.equal(evaluateStepJob({status:'completed',conclusion:'success',steps:[]}), 'NO_EXECUTED_STEP_EVIDENCE');
});
test('exact PR head required for run inclusion',()=>{
 const data=snapshot();data.prs[0].workflowRuns[0].headSha=SHA_C;
 const result=evaluateSnapshot(data,new Date('2026-11-07T23:01:00.000Z'));
 assert.equal(result.prs[0].evidenceRunCount,0);
 assert.equal(result.prs[1].evidenceRunCount,1);
});
test('stale snapshot remains NO-GO',()=>{
 const report=evaluateSnapshot(snapshot(),new Date('2026-11-08T00:00:00Z'));
 assert.equal(report.sourceFresh,false);assert.equal(report.prs[0].releaseDecision,'NO_GO');
});
test('reject unrelated or incomplete source evidence',()=>{
 const data=snapshot();data.repository='nageshmadaram/sterling-v2';
 assert.throws(()=>evaluateSnapshot(data),/incorrect repository/);
 const other=snapshot();other.prs.pop();assert.throws(()=>evaluateSnapshot(other),/Expected Phase/);
});
test('CI pagination truncation is a release blocker',()=>{
 const data=snapshot();
 data.prs[0].runsPageComplete=false;
 data.prs[1].workflowRuns[0].jobsPageComplete=false;
 const report=evaluateSnapshot(data,new Date('2026-11-07T23:01:00.000Z'));
 assert.ok(report.prs[0].blockingIssues.some(x=>x.includes('pagination incomplete')));
 assert.ok(report.prs[1].blockingIssues.some(x=>x.includes('pagination incomplete')));
 assert.equal(report.prs[0].releaseDecision,'NO_GO');
});

test('open draft does not confer approval even with green test steps',()=>{
 const data=snapshot();data.prs[0].workflowRuns[0].jobs[0]={status:'completed',conclusion:'success',steps:[{name:'pytest',startedAt:'2026-11-07T23:00:00.000Z',conclusion:'success'}]};
 const report=evaluateSnapshot(data,new Date('2026-11-07T23:01:00Z'));
 assert.equal(report.prs[0].executedSuccessCount,1);
 assert.equal(report.prs[0].releaseDecision,'NO_GO');
 assert.equal(report.productionApproved,false);
});
