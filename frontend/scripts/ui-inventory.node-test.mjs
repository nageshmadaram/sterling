import {test} from 'node:test';
import assert from 'node:assert/strict';
import {inspectJSX} from './ui-inventory.mjs';
test('parses TSX, including self-closing controls, labelled dialogs and dynamic API calls',()=>{
 const r=inspectJSX('fixture.tsx',`import {api} from './api';const name:string='Dialog';export function Screen(){api.get('/me');api.post(\`/items/\${name}\`);return <><button/><form><input/></form><section role="dialog" aria-label="Example"/><dialog aria-labelledby={name}/></>}`);
 assert.equal(r.buttons,1);assert.equal(r.forms,1);assert.equal(r.inputs,1);assert.equal(r.dialogs.length,2);assert.equal(r.dialogs[0].label,'Example');assert.deepEqual(r.imports,['./api']);assert.equal(r.apiCalls.length,2);assert.equal(r.sha256.length,64);
});
test('keeps static artifacts in the ledger and fails on malformed source',()=>{assert.equal(inspectJSX('static.tsx','export const n=1').buttons,0);assert.throws(()=>inspectJSX('bad.tsx','const broken=<button>'));});

test('parses TypeScript assertions without treating them as JSX',()=>{const r=inspectJSX('assertions.ts','const value = <Record<string, unknown>>{}; export {value};');assert.equal(r.buttons,0);});
