import {parse} from '@babel/parser';
import {createHash} from 'node:crypto';
/** Static JSX sites, not rendered states or runtime certification. */
export function inspectJSX(file,text){
 const source=parse(text,{sourceType:'module',plugins:file.endsWith('.tsx')?['typescript','jsx']:['typescript'],errorRecovery:false});
 const record={file,sha256:createHash('sha256').update(text).digest('hex'),lines:text.split('\n').length,buttons:0,forms:0,inputs:0,dialogs:[],imports:[],apiCalls:[]};
 const raw=node=>node?text.slice(node.start,node.end):'';
 function visit(node){
  if(!node||typeof node!=='object')return;
  if(node.type==='ImportDeclaration')record.imports.push(node.source.value);
  if(node.type==='JSXOpeningElement'){
   const tag=raw(node.name),attrs={};for(const a of node.attributes)if(a.type==='JSXAttribute')attrs[raw(a.name)]=a.value?.type==='StringLiteral'?a.value.value:raw(a.value)||true;
   if(tag==='button')record.buttons++;if(tag==='form')record.forms++;if(['input','select','textarea'].includes(tag))record.inputs++;
   if(tag==='dialog'||['dialog','alertdialog'].includes(attrs.role))record.dialogs.push({line:node.loc.start.line,label:attrs['aria-label']||attrs['aria-labelledby']||null,className:attrs.className||null});
  }
  if(node.type==='CallExpression'&&node.callee?.type==='MemberExpression'&&node.callee.object?.name==='api')record.apiCalls.push({line:node.loc.start.line,method:raw(node.callee.property),path:raw(node.arguments[0]).slice(0,240)});
  for(const [key,value] of Object.entries(node)){if(['loc','start','end','extra','comments','tokens'].includes(key))continue;if(Array.isArray(value))value.forEach(visit);else if(value&&typeof value==='object')visit(value);}
 }
 visit(source.program);return record;
}
