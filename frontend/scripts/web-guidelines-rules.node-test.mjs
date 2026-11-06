import test from 'node:test';
import assert from 'node:assert/strict';
import { inspect } from './web-guidelines-rules.mjs';
const rules = (text, file='fixture.tsx') => inspect(file,text).map(f=>f.rule);
test('JSX inventory ignores markup mentioned in comments',()=>{
  assert.deepEqual(rules('/** <img> and <div onClick={x}> */\nexport const X=()=> <img alt="" width={24} height={24} src="x"/>;'),[]);
});
test('JSX attributes survive arrow functions and multiline props',()=>{
  assert.deepEqual(rules('const X=()=> <img onLoad={()=>true}\n alt="Artwork" width={24} height={24}/>;'),[]);
});
test('typed generic components and spread attributes remain valid with the native compiler toolchain',()=>{
  assert.deepEqual(rules('type Props<T>={value:T}; const View=<T,>(p:Props<T>)=><input name="value" value={String(p.value)}/>;'),[]);
  assert.deepEqual(rules('const View=(props:{alt:string})=><img {...props}/>;'),[]);
});
test('commented paste handlers do not create critical findings and malformed JSX fails closed',()=>{
  assert.deepEqual(rules('// onPaste={e=>e.preventDefault()}\nconst X=()=> <input name="value"/>;'),[]);
  assert.throws(()=>rules('const X=()=> <input'),SyntaxError);
});
test('reports missing image alt and intrinsic dimensions',()=>{
  assert.deepEqual(rules('const X=()=> <img src="x"/>;'),['image-without-alt','image-without-dimensions']);
});
test('reports unnamed form inputs and nonsemantic click targets',()=>{
  assert.deepEqual(rules('const X=()=> <div onClick={()=>go()}><input /></div>;'),['nonsemantic-click','input-without-name']);
});
test('detects disabled zoom, blocked paste and unbounded transitions',()=>{
  assert.ok(rules('<meta name="viewport" content="maximum-scale=1"/>','index.html').includes('zoom-disabled'));
  assert.ok(rules('const X=()=> <input name="x" onPaste={e=>e.preventDefault()}/>;').includes('paste-blocked'));
  assert.ok(rules('button{transition:all 1s}','fixture.css').includes('transition-all'));
});
