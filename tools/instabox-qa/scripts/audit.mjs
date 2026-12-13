#!/usr/bin/env node
import fs from 'node:fs/promises';
import path from 'node:path';
import { evaluateSnapshot } from '../src/gates.mjs';

const base=path.resolve(import.meta.dirname,'..');
const input=path.join(base,'evidence/git-current.json');
const reportDir=path.join(base,'reports');
await fs.mkdir(reportDir,{recursive:true});
const evidence=JSON.parse(await fs.readFile(input,'utf8'));
const report=evaluateSnapshot(evidence);
await fs.writeFile(path.join(reportDir,'main-gate.json'),JSON.stringify(report,null,2)+'\n');
const lines=[
'# Sterling Main — InstaBox QA Release Gate',
'','Read-only GitHub CI snapshot; independent source-clone and source-test acceptance must be verified separately.',
'','Source snapshot: '+report.sourceGeneratedAt,
'','Snapshot fresh (<=15 min): '+report.sourceFresh,
'','Main SHA: `'+report.mainSha+'`',
'',
'| PR | Head SHA | Runs | Jobs | Jobs with 0 steps | Executed step failures | Release |',
'|---|---|---:|---:|---:|---:|---|',
...report.prs.map(p=>'| #'+p.number+' | `'+p.headSha.slice(0,12)+'` | '+p.evidenceRunCount+' | '+p.evidenceJobCount+' | '+p.zeroStepJobCount+' | '+p.executedFailureCount+' | **NO-GO** |'),
'', '## Blockers'
];
for(const pr of report.prs){
  lines.push('','### PR #'+pr.number);
  lines.push(...pr.blockingIssues.map(x=>'- '+x));
}
lines.push('','No merge, release publication, broker session or live order path has been authorized.');
await fs.writeFile(path.join(reportDir,'main-gate.md'),lines.join('\n')+'\n');
console.log(lines.join('\n'));
if (!report.sourceFresh) process.exitCode=2;
