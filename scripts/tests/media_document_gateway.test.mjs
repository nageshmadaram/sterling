import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp,mkdir,rm,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import net from 'node:net';
import http from 'node:http';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
async function freePort(){
 const s=net.createServer();await new Promise(r=>s.listen(0,'127.0.0.1',r));
 const p=s.address().port;await new Promise(r=>s.close(r));return p;
}
test('gateway inlines authorized opaque player assets without exposing private files',{timeout:15000},async()=>{
 const dir=await mkdtemp(path.join(tmpdir(),'sterling-media-inline-'));
 let gateway,backend;
 try{
  const sha='a'.repeat(40),nonce='fixtureNonce12345678';
  await mkdir(path.join(dir,'media'),{recursive:true});
  await writeFile(path.join(dir,'index.html'),'<html>PRIVATE APP</html>');
  await writeFile(path.join(dir,'sterling-build.json'),JSON.stringify({sha}));
  await writeFile(path.join(dir,'media/interface.css'),'.hidden{display:none}');
  await writeFile(path.join(dir,'media/play.js'),'window.playerReady=true;');
  const backendPort=await freePort();
  backend=http.createServer((req,res)=>{
   if(!req.url.startsWith('/api/v1/media/')||!req.url.includes('/document')){
    res.writeHead(401);res.end();return;
   }
   if(!req.headers.cookie?.includes('sterling_media_tv=fixture')&&!req.headers.cookie?.includes('sterling_media_radio=fixture')){
    res.writeHead(401);res.end();return;
   }
   res.writeHead(200,{'content-type':'text/html','content-security-policy':
    "sandbox allow-scripts; default-src 'none'; script-src 'self' 'nonce-"+nonce+"'; style-src 'self' 'unsafe-inline'"});
   res.end('<html><body><link rel="stylesheet" href="/media/interface.css?v='+sha+'"><div class="hidden"></div>'+
    '<script nonce="'+nonce+'" src="/media/play.js?v='+sha+'"></script></body></html>');
  });
  await new Promise(r=>backend.listen(backendPort,'127.0.0.1',r));
  const port=await freePort(),origin='http://127.0.0.1:'+port;
  gateway=spawn(process.execPath,[path.join(root,'scripts/serve_frontend.mjs')],{
   cwd:root,env:{...process.env,STERLING_STATIC_ROOT:dir,STERLING_WEB_PORT:String(port),
    STERLING_API_TARGET:'http://127.0.0.1:'+backendPort,
    STERLING_RELEASE_MANIFEST:path.join(dir,'missing.json')},stdio:'ignore'
  });
  let up=false;for(let n=0;n<80;n++){
   try{if((await fetch(origin+'/__sterling_web_health')).ok){up=true;break;}}catch{}
   await new Promise(r=>setTimeout(r,40));
  }
  assert.ok(up,'gateway ready');
  for(const kind of ['tv','radio']){
   const url=origin+'/api/v1/media/'+kind+'/document?ui='+sha;
   assert.equal((await fetch(url)).status,401,'backend cookie checked');
   const response=await fetch(url,{headers:{cookie:'sterling_media_'+kind+'=fixture'}});
   assert.equal(response.status,200,kind);
   assert.equal(response.headers.get('cache-control'),'private, no-store');
   assert.match(response.headers.get('content-security-policy'),/sandbox allow-scripts/);
   assert.doesNotMatch(response.headers.get('content-security-policy'),/allow-same-origin/);
   const html=await response.text();
   assert.match(html,/\.hidden\{display:none\}/);
   assert.match(html,/nonce="fixtureNonce12345678"/);
   assert.match(html,/data-sterling-media-asset="\/media\/play\.js"/);
   assert.doesNotMatch(html,/<script\b[^>]*src="\/media\//);
   assert.doesNotMatch(html,/<link\b[^>]*href="\/media\//);
  }
  assert.equal((await fetch(origin+'/media/interface.css')).status,404);
  assert.equal((await fetch(origin+'/media/play.js')).status,404);
 }finally{
  gateway?.kill('SIGTERM');
  if(gateway)await new Promise(r=>gateway.once('exit',r));
  if(backend)await new Promise(r=>backend.close(r));
  await rm(dir,{recursive:true,force:true});
 }
});
