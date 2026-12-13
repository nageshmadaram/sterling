#!/usr/bin/env node
import {execFileSync} from 'node:child_process';
import fs from 'node:fs/promises';
import path from 'node:path';
import {evaluateMain} from '../src/main-evidence.mjs';
const REPO='nageshmadaram/sterling';
const out=path.resolve(import.meta.dirname,'../evidence');
const reports=path.resolve(import.meta.dirname,'../reports');
function gh(route){
  try{return JSON.parse(execFileSync('gh',['api',route],{encoding:'utf8',stdio:['ignore','pipe','pipe'],timeout:30000,maxBuffer:16*1024*1024}));}
  catch{throw Error('GitHub read failed; verify read-only authorization and network');}
}
function main(){const sha=gh('repos/'+REPO+'/git/ref/heads/main')?.object?.sha;if(!/^[0-9a-f]{40}$/.test(sha??''))throw Error('Invalid main SHA');return sha;}
function enumerate(route,key,maxPages){
  const items=[];let total=null;
  for(let page=1;page<=maxPages;page++){
    const r=gh(route+(route.includes('?')?'&':'?')+'per_page=100&page='+page);
    if(!Array.isArray(r[key])||!Number.isInteger(r.total_count)||r.total_count<0)throw Error('Invalid GitHub pagination');
    if(total!==null&&r.total_count!==total)return {items,complete:false};
    total=r.total_count;items.push(...r[key]);
    if(items.length>=total)return {items,complete:items.length===total&&new Set(items.map(x=>x.id)).size===items.length};
    if(!r[key].length)return {items,complete:false};
  }
  return {items,complete:false};
}
const mainSha=main();
const startedAt=new Date().toISOString();
const page=enumerate('repos/'+REPO+'/actions/runs?head_sha='+mainSha,'workflow_runs',3);
let complete=page.complete;
const runs=[];
for(const run of page.items){
  if(run.head_sha!==mainSha){complete=false;continue;}
  const p=enumerate('repos/'+REPO+'/actions/runs/'+run.id+'/jobs','jobs',3);
  complete=complete&&p.complete;
  runs.push({id:run.id,headSha:run.head_sha,status:run.status,conclusion:run.conclusion,jobs:p.items.map(j=>({id:j.id,name:j.name,status:j.status,conclusion:j.conclusion,steps:(j.steps??[]).map(s=>({status:s.status,conclusion:s.conclusion}))}))});
}
complete=complete&&main()===mainSha;
const snapshot={schema:'sterling-main-ci-v1',repository:REPO,mainSha,generatedAt:startedAt,complete,runs};
const report=evaluateMain(snapshot);
await fs.mkdir(out,{recursive:true,mode:0o700});
await fs.mkdir(reports,{recursive:true,mode:0o700});
for(const [file,value] of [[path.join(out,'main-current.json'),snapshot],[path.join(reports,'main-current-audit.json'),report]]){
  const temp=file+'.'+process.pid+'.tmp';
  await fs.writeFile(temp,JSON.stringify(value,null,2)+'\n',{mode:0o600,flag:'wx'});
  await fs.rename(temp,file);
}
console.log(JSON.stringify(report,null,2));
if(!report.ciEvidenceComplete)process.exitCode=2;
