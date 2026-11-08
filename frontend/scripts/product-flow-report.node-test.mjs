import {test} from 'node:test';import assert from 'node:assert/strict';
import {playwrightCases,junitCases,summariseFlows,renderReport} from './product-flow-report.mjs';
const catalog={flows:[{id:'one',title:'Flow',area:'Test',checks:[{suite:'browser',file:'frontend/e2e/flow.spec.ts',match:'case'}],steps:['Do the thing'],acceptance:'Synthetic only'}]};
test('a skipped, interrupted, failed or unexecuted case cannot become a passing flow',()=>{
 for(const status of ['skipped','interrupted','failed',undefined]){const report={suites:[{specs:[{file:'e2e/flow.spec.ts',title:'case',tests:[{results:status?[{status}]:[]}]}]}]};assert.notEqual(summariseFlows(catalog,playwrightCases(report).cases)[0].status,'passed');}
 assert.equal(summariseFlows(catalog,[])[0].status,'not_run');
});
test('every linked scope must execute, and unmatched files never certify a flow',()=>{
 const passed={suite:'browser',file:'e2e/flow.spec.ts',title:'case',status:'passed'};assert.equal(summariseFlows(catalog,[passed])[0].status,'passed');assert.equal(summariseFlows(catalog,[{...passed,file:''}])[0].status,'not_run');
 const both={flows:[{...catalog.flows[0],checks:[...catalog.flows[0].checks,{suite:'backend',file:'backend/test.py',match:''}]}]};assert.equal(summariseFlows(both,[passed])[0].status,'not_run');
});
test('backend collection errors, assertions and skips remain distinct',()=>{
 const r=junitCases('<testsuites><testsuite><testcase classname="tests.test_a" name="pass"/><testcase classname="tests.test_a" name="fail"><failure>wrong</failure></testcase><testcase classname="tests.test_a" name="skip"><skipped/></testcase><error>collection</error></testsuite></testsuites>');assert.deepEqual(r.cases.map(c=>c.status),['passed','failed','not_run']);assert.deepEqual(r.errors,['collection']);
});
test('mixed backend and native publisher reports link to their real source files',()=>{
 const parsed=junitCases('<testsuites><testsuite><testcase classname="tests.test_a" name="a"/><testcase classname="backend.tests.test_b" name="b"/><testcase classname="scripts.tests.test_frontend_only_promotion" name="c"/></testsuite></testsuites>');
 assert.deepEqual(parsed.cases.map(c=>c.file),['backend/tests/test_a.py','backend/tests/test_b.py','scripts/tests/test_frontend_only_promotion.py']);
});
test('missing Python source labels are explicit errors, not guessed source evidence',()=>{
 const parsed=junitCases('<testsuites><testsuite><testcase classname="" name="test_native"/></testsuite></testsuites>');
 assert.equal(parsed.cases[0].file,'');assert.match(parsed.errors[0],/lack source labels/);
 const flow={flows:[{...catalog.flows[0],checks:[{suite:'backend',file:'scripts/tests/test_frontend_only_promotion.py'}]}]};
 assert.equal(summariseFlows(flow,parsed.cases)[0].status,'not_run');
});
test('failure content is escaped in the portable report',()=>{const flows=summariseFlows(catalog,[{suite:'browser',file:'e2e/flow.spec.ts',title:'case',status:'failed',error:'<img src=x onerror=alert(1)>'}]);const html=renderReport({flows,errors:[],current:true,context:{sha:'test'}});assert(html.includes('&lt;img'));assert(!html.includes('<img src=x'));});
test('a retry-only success remains a regression to investigate',()=>{
 const report={suites:[{specs:[{file:'e2e/flow.spec.ts',title:'case',tests:[{status:'flaky',results:[{status:'failed'},{status:'passed'}]}]}]}]};
 const parsed=playwrightCases(report);assert.equal(parsed.cases[0].status,'failed');assert.match(parsed.cases[0].error,/retry/);
});
test('historical source is labelled even when recorded cases passed',()=>{
 const flows=summariseFlows(catalog,[{suite:'browser',file:'e2e/flow.spec.ts',title:'case',status:'passed'}]);
 assert.match(renderReport({flows,errors:[],current:false,context:{sha:'old'}}),/results are historical/);
});
