import fs from 'node:fs';
import path from 'node:path';
import {JSDOM} from 'jsdom';
const normal=value=>String(value||'').replaceAll('\\','/');
export function playwrightCases(report,suite='browser'){
 const cases=[];
 function walk(group){
  for(const spec of group.specs||[])for(const test of spec.tests||[]){
   const result=test.results?.at(-1);const actual=result?.status;
   const status=!result||actual==='skipped'?'not_run':actual==='passed'&&test.status!=='flaky'?'passed':'failed';
   cases.push({suite,file:normal(spec.file||group.file),title:spec.title,status,durationMs:result?.duration||0,error:test.status==='flaky'?'Passed only after retry; investigate this unstable case.':result?.error?.message||result?.errors?.[0]?.message||'',attachments:(result?.attachments||[]).filter(a=>a.path).map(a=>({name:a.name,path:a.path}))});
  }
  for(const child of group.suites||[])walk(child);
 }
 for(const group of report.suites||[])walk(group);
 return {cases,errors:(report.errors||[]).map(error=>error.message||String(error))};
}
export function junitCases(xml){
 const dom=new JSDOM(xml,{contentType:'text/xml'});const doc=dom.window.document;
 if(doc.querySelector('parsererror'))throw Error('Malformed backend JUnit report');
 const cases=[...doc.querySelectorAll('testcase')].map(node=>{const name=normal(node.getAttribute('classname')).replaceAll('.','/');return {suite:'backend',file:name?(/^(backend|scripts)\//.test(name)?'':'backend/')+name+'.py':'',title:node.getAttribute('name')||'',status:node.querySelector('failure,error')?'failed':node.querySelector('skipped')?'not_run':'passed',durationMs:Number(node.getAttribute('time')||0)*1000,error:node.querySelector('failure,error')?.textContent||'',attachments:[]};});
 const errors=[...doc.querySelectorAll('testsuite>error')].map(node=>node.textContent||'Suite error');
 if(cases.some(item=>!item.file))errors.push('Python cases lack source labels. Check the pytest repository root; unidentified cases cannot certify a linked flow.');
 dom.window.close();return {cases,errors};
}
export function vitestCases(report,root){
 const cases=[];
 for(const file of report.testResults||[])for(const test of file.assertionResults||[])cases.push({suite:'ui',file:normal(path.relative(root,file.name)),title:test.fullName||test.title,status:test.status==='passed'?'passed':['pending','todo','skipped'].includes(test.status)?'not_run':'failed',error:(test.failureMessages||[]).join('\n'),durationMs:test.duration||0,attachments:[]});
 return {cases,errors:report.numFailedTestSuites&&!cases.length?['UI test suite failed before cases executed']:[]};
}
export function summariseFlows(catalog,cases){
 return catalog.flows.map(flow=>{
  const linked=flow.checks.map(check=>({...check,cases:cases.filter(item=>item.suite===check.suite&&!!item.file&&(normal(item.file).endsWith(normal(check.file))||normal(check.file).endsWith(normal(item.file)))&&(!check.match||new RegExp(check.match,'i').test(item.title)))}));
  const matched=[...new Set(linked.flatMap(check=>check.cases))];
  const missing=linked.filter(check=>!check.cases.length).map(({suite,file,match})=>({suite,file,match}));
  const status=matched.some(item=>item.status==='failed')?'failed':missing.length||!matched.length||matched.some(item=>item.status==='not_run')?'not_run':'passed';
  return {...flow,status,matched,missing,counts:{passed:matched.filter(x=>x.status==='passed').length,failed:matched.filter(x=>x.status==='failed').length,not_run:matched.filter(x=>x.status==='not_run').length}};
 });
}
const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export function renderReport(report){
 const count=status=>report.flows.filter(f=>f.status===status).length;
 return `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Sterling flow checks</title><style>
 :root{color-scheme:light dark;font:15px/1.6 system-ui;background:light-dark(#f5f7fa,#0c121b);color:light-dark(#172132,#e5edf5)}*{box-sizing:border-box}body{max-width:1180px;margin:auto;padding:clamp(16px,4vw,48px)}h1{font-size:clamp(26px,4vw,42px);line-height:1.2}h2{margin:0;font-size:18px}p{max-width:90ch}nav,.counts{display:flex;flex-wrap:wrap;gap:12px;margin:24px 0}.counts span{padding:14px 20px;border:1px solid #71809666;border-radius:12px}button{padding:9px 14px;min-height:44px;font:inherit;border:1px solid #71809666;border-radius:8px;cursor:pointer;background:transparent;color:inherit}button[aria-pressed=true]{background:light-dark(#dce7f2,#243a50)}article{border:1px solid #71809666;border-left:4px solid #8c9bad;border-radius:12px;padding:20px;margin:16px 0;background:light-dark(#fff,#141f2d)}article[data-status=passed]{border-left-color:#26835c}article[data-status=failed]{border-left-color:#d06364}.state{float:right;font-weight:700}pre,code{font:12px/1.6 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}details{margin-top:12px}summary{cursor:pointer;min-height:44px;overflow-wrap:anywhere}li{margin:6px 0}.note{border:1px solid #71809666;padding:16px;border-radius:10px}a{color:inherit}article[hidden]{display:none}:focus-visible{outline:3px solid #489bda;outline-offset:3px}@media(max-width:600px){.state{float:none;display:block}article{padding:15px}}</style>
 <header><small>STERLING · REGRESSION EVIDENCE</small><h1>Know which flow failed.</h1><p>Automated checks and acceptance procedures, grouped by application flow. These are synthetic tests; a pass does not authorize live trading or certify a real broker, stream or restore.</p><p><code>${escape(report.context?.sha||'Unknown source')} · ${escape(report.generatedAt)} · ${report.current?'Current recorded source fingerprint':'Source changed or run context missing: results are historical'}</code></p></header>
 <div class="counts"><span>${count('passed')} linked scopes passed</span><span>${count('failed')} flows failed</span><span>${count('not_run')} incomplete / not run</span></div>
 <p class="note">CI billing failures, skipped checks, missing reports and unexecuted cases never count as passed. These tests do not establish a real restore result; read the current dated operational proof. Use the case details and logs to identify the actual assertion.</p>
 ${report.errors.length?`<section role="alert"><h2>Run or collection errors</h2><pre>${escape(report.errors.join('\n'))}</pre></section>`:''}
 <nav aria-label="Filter flow results">${['all','failed','not_run','passed'].map((s,i)=>`<button type="button" data-filter="${s}" aria-pressed="${i===0}">${s==='not_run'?'Incomplete / not run':s[0].toUpperCase()+s.slice(1)}</button>`).join('')}</nav>
 ${report.flows.map(flow=>`<article data-status="${flow.status}"><span class="state">${escape(flow.status.replace('_',' ').toUpperCase())}</span><small>${escape(flow.area)} · ${escape(flow.id)}</small><h2>${escape(flow.title)}</h2><p>${flow.counts.passed} passed · ${flow.counts.failed} failed · ${flow.counts.not_run} skipped; ${flow.missing.length} missing linked scopes.</p><details ${flow.status==='failed'?'open':''}><summary>Executed cases and failures</summary>${flow.matched.length?flow.matched.map(item=>`<details ${item.status==='failed'?'open':''}><summary>${escape(item.status)} · ${escape(item.title)}</summary><code>${escape(item.file)}</code>${item.error?`<pre>${escape(item.error.slice(0,8000))}</pre>`:''}</details>`).join(''):'<p>No linked cases executed in these reports.</p>'}${flow.missing.map(check=>`<p>Not run: <code>${escape(check.suite+' '+check.file+(check.match?' · '+check.match:''))}</code></p>`).join('')}</details><details><summary>Acceptance procedure and scope</summary><ol>${flow.steps.map(step=>`<li>${escape(step)}</li>`).join('')}</ol><p>${escape(flow.acceptance)}</p></details></article>`).join('')}
 <p id="filter-empty" role="status" hidden>No flows in this filter.</p>
 <script>document.querySelectorAll('[data-filter]').forEach(button=>button.addEventListener('click',()=>{document.querySelectorAll('[data-filter]').forEach(item=>item.setAttribute('aria-pressed',String(item===button)));document.querySelectorAll('article').forEach(item=>item.hidden=button.dataset.filter!=='all'&&item.dataset.status!==button.dataset.filter);const empty=document.getElementById('filter-empty');empty.hidden=!!document.querySelector('article:not([hidden])');empty.textContent=button.dataset.filter==='failed'?'No failing flows in this report.':button.dataset.filter==='not_run'?'No incomplete flows in this report.':'No flows in this filter.'}));</script></html>`;
}
