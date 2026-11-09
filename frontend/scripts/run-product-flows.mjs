#!/usr/bin/env node
/** Offline-first regression runner. No runtime DB, broker session or credentials. */
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync,execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {playwrightCases,junitCases,vitestCases,summariseFlows,renderReport} from './product-flow-report.mjs';
const frontend=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..'),root=path.dirname(frontend);
const output=path.join(frontend,'test-results/product-flow-report');fs.mkdirSync(output,{recursive:true});
const catalog=JSON.parse(fs.readFileSync(path.join(frontend,'scripts/product-flow-catalog.json'),'utf8'));
const requested=process.argv.find(a=>a.startsWith('--suite='))?.split('=')[1]||'all';
if(!['all','browser','backend','ui','media','report'].includes(requested))throw Error('Use --suite=all|browser|backend|ui|media|report');
const backendFiles=[...new Set(catalog.flows.flatMap(f=>f.checks.filter(c=>c.suite==='backend').map(c=>c.file)))];
const uiFiles=[...new Set(catalog.flows.flatMap(f=>f.checks.filter(c=>c.suite==='ui').map(c=>c.file)))];
uiFiles.push('frontend/src/components/__tests__/WorkspaceChooser.test.tsx','frontend/src/components/admin/__tests__/Administration.test.tsx','frontend/src/components/stellar/__tests__/StellarHub.test.tsx','frontend/src/components/stellar/__tests__/StellarAppShell.test.tsx','frontend/src/components/kite/__tests__/DeliveryFlowView.test.tsx','frontend/src/components/kite/__tests__/GitHubMergePanel.test.tsx');
const ids=new Set();for(const flow of catalog.flows){if(ids.has(flow.id))throw Error('Duplicate flow '+flow.id);ids.add(flow.id);for(const check of flow.checks)if(!fs.existsSync(path.join(root,check.file)))throw Error('Missing linked test '+check.file);}
function fingerprint(){
 const listing=execFileSync('git',['ls-files','-co','--exclude-standard','-z','--','frontend','backend','scripts','sterling-radio','sterling-iptv'],{cwd:root}).toString().split('\0');
 const hash=createHash('sha256');for(const file of [...new Set(listing)].filter(Boolean).sort()){const target=path.join(root,file);if(!fs.existsSync(target))continue;const stat=fs.lstatSync(target);if(stat.isFile())hash.update(file+'\0').update(fs.readFileSync(target));else if(stat.isSymbolicLink())hash.update(file+'\0link\0'+fs.readlinkSync(target));}return hash.digest('hex');
}
let context,runErrors=[],commands=[];
const contextFile=path.join(output,'context.json');
if(requested==='report'){
 try{context=JSON.parse(fs.readFileSync(contextFile,'utf8'));runErrors=context.errors||[];commands=context.commands||[];}catch{runErrors.push('No recorded run context. Run npm run check:flows first.');}
}else{
 context={sha:execFileSync('git',['rev-parse','HEAD'],{cwd:root}).toString().trim(),sourceFingerprint:fingerprint(),startedAt:new Date().toISOString(),suite:requested};
 // Do not combine stale reports from a previous invocation with a partial run.
 for(const file of ['backend.xml','ui.json','browser.json','media.json'])fs.rmSync(path.join(output,file),{force:true});
}
function run(label,command,args,cwd=frontend,extraEnv={}){
 const disk=fs.statfsSync(root);if(disk.bavail*disk.bsize<2*1024**3){runErrors.push(label+': blocked to preserve the existing 2 GiB disk reserve.');commands.push({label,status:'blocked'});return false;}
 const log=path.join(output,label+'.log'),fd=fs.openSync(log,'w');console.log(`Checking ${label}…`);
 let result;try{result=spawnSync(command,args,{cwd,env:{...process.env,...extraEnv},stdio:['ignore',fd,fd],timeout:(label==='browser'||label==='media'?45:15)*60*1000});}finally{fs.closeSync(fd);}
 const status=result.error?'blocked':result.status===0?'passed':'failed';commands.push({label,status,exitCode:result.status,log});if(result.error||result.status!==0)runErrors.push(`${label}: ${result.error?.message||'exit '+result.status}. See ${path.relative(root,log)}`);return status==='passed';
}
if(requested==='all'||requested==='backend'){
 const python=process.env.STERLING_TEST_PYTHON||path.join(root,'backend/.venv/bin/python');
 if(!fs.existsSync(python))runErrors.push('Backend checks not run: set STERLING_TEST_PYTHON to the configured test runtime Python. No substitute database/runtime is created.');
 else run('backend',python,['-m','pytest','-p','offline_test_guard','-c',path.join(root,'backend/pytest.ini'),'--rootdir='+root,...backendFiles.map(f=>path.relative(path.join(root,'backend'),path.join(root,f))),'-q','--junitxml='+path.join(output,'backend.xml')],path.join(root,'backend'),{PYTHONPATH:path.join(frontend,'scripts')+path.delimiter+(process.env.PYTHONPATH||'')});
}
if(requested==='all'||requested==='ui')run('ui','npx',['vitest','run',...new Set(uiFiles.map(f=>f.replace(/^frontend\//,''))),'--reporter=json','--outputFile='+path.join(output,'ui.json')]);
if(requested==='all'||requested==='browser'){
 if(run('build','npm',['run','build']))run('browser','npx',['playwright','test','-c','playwright.flows.config.ts'],frontend,{PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH||'/opt/google/chrome/chrome'});
 else runErrors.push('Browser cases not run: production build failed; stale built assets were not tested.');
}
if(requested==='all'||requested==='media'){
 fs.rmSync(path.join(frontend,'test-results/media/results.json'),{force:true});
 run('media','npx',['playwright','test','-c','playwright.media.config.ts','library.spec.ts','discovery-geography.spec.ts'],frontend,{MEDIA_CHROME_PATH:process.env.MEDIA_CHROME_PATH||process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH||'/opt/google/chrome/chrome'});
 const media=path.join(frontend,'test-results/media/results.json');if(fs.existsSync(media))fs.copyFileSync(media,path.join(output,'media.json'));
}
const cases=[];for(const [file,parser] of [['backend.xml',junitCases],['ui.json',x=>vitestCases(JSON.parse(x),root)],['browser.json',x=>playwrightCases(JSON.parse(x))],['media.json',x=>playwrightCases(JSON.parse(x),'media')]]){
 try{const content=fs.readFileSync(path.join(output,file),'utf8');const result=parser(content);cases.push(...result.cases);runErrors.push(...result.errors);}catch(error){if(error.code!=='ENOENT')runErrors.push(file+': '+error.message);}
}
if(context){context.errors=runErrors;context.commands=commands;if(requested!=='report')fs.writeFileSync(contextFile,JSON.stringify(context,null,2)+'\n');}
const report={schema:1,generatedAt:new Date().toISOString(),context,current:!!context&&context.sourceFingerprint===fingerprint(),errors:runErrors,commands,caseCounts:{passed:cases.filter(c=>c.status==='passed').length,failed:cases.filter(c=>c.status==='failed').length,not_run:cases.filter(c=>c.status==='not_run').length},flows:summariseFlows(catalog,cases)};
if(requested==='all'&&report.flows.some(flow=>flow.status==='not_run'))report.errors.push('Full run has incomplete or unexecuted linked scopes; inspect the flow report.');
if(!report.current)report.errors.push('Recorded source fingerprint differs from the current files; rerun the affected checks.');
fs.writeFileSync(path.join(output,'summary.json'),JSON.stringify(report,null,2)+'\n');fs.writeFileSync(path.join(output,'index.html'),renderReport(report));
console.log(JSON.stringify({sourceCurrent:report.current,cases:report.caseCounts,flows:Object.fromEntries(['passed','failed','not_run'].map(s=>[s,report.flows.filter(f=>f.status===s).length])),errors:report.errors,report:path.join(output,'index.html')},null,2));
process.exitCode=runErrors.length||cases.some(c=>c.status==='failed')||report.flows.some(f=>f.status==='failed')?1:0;
