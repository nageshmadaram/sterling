import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp,mkdir,rm,writeFile,readFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import net from 'node:net';
import http from 'node:http';
import {fileURLToPath} from 'node:url';
import {createHmac} from 'node:crypto';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const script=path.join(root,'scripts/serve_frontend.mjs');
const part=x=>Buffer.from(JSON.stringify(x)).toString('base64url');
const access=[part({alg:'HS256',typ:'JWT'}),part({mfa:true,exp:Math.floor(Date.now()/1000)+480}), 'signature'].join('.');

async function openPort(){
 const listener=net.createServer();await new Promise(resolve=>listener.listen(0,'127.0.0.1',resolve));
 const number=listener.address().port;await new Promise(resolve=>listener.close(resolve));return number;
}

async function harness(run){
 const directory=await mkdtemp(path.join(tmpdir(),'sterling-navigation-auth-'));
 let child;let valid=true;
 const backend=http.createServer((req,res)=>{
  const json=(status,body)=>{res.writeHead(status,{'content-type':'application/json'});res.end(JSON.stringify(body));};
  if(req.method==='GET'&&req.url==='/api/v1/auth/me')return json(valid && req.headers.authorization===`Bearer ${access}`?200:401,{user_id:'verified'});
  if(req.method==='POST'&&req.url==='/api/v1/auth/mfa/verify')return json(200,{access_token:access,refresh_token:'refresh'});
  if(req.method==='POST'&&req.url==='/api/v1/auth/mfa/enroll/confirm')return json(200,{session:{access_token:access,refresh_token:'refresh'},recovery_codes:[]});
  if(req.method==='POST'&&req.url==='/api/v1/auth/refresh')return json(200,{access_token:access,refresh_token:'refresh'});
  if(req.method==='POST'&&req.url==='/api/v1/auth/login')return json(200,{challenge_token:'one-time',requires_totp:true});
  if(req.method==='POST'&&req.url==='/api/v1/auth/logout')return json(200,{ok:true});
  return json(req.headers.authorization===`Bearer ${access}`?200:401,{source:'fake-backend'});
 });
 backend.on('upgrade',(_req,socket)=>{
  socket.end('HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n\r\n');
 });
 try{
  await mkdir(path.join(directory,'assets'));
  await writeFile(path.join(directory,'index.html'),'<html>PROTECTED DOCUMENT</html>');
  await writeFile(path.join(directory,'login.html'),'<html>PUBLIC LOGIN ONLY</html>');
  await writeFile(path.join(directory,'login-qr.js'),'// qr helper');
  await writeFile(path.join(directory,'favicon.svg'),'<svg></svg>');
  await writeFile(path.join(directory,'sterling-changelog.json'),'{"secret":"release-metadata"}');
  await writeFile(path.join(directory,'assets/app.js'),'// static login bootstrap');
  await writeFile(path.join(directory,'sterling-build.json'),JSON.stringify({sha:'a'.repeat(40)}));
  const backendPort=await openPort();await new Promise(resolve=>backend.listen(backendPort,'127.0.0.1',resolve));
  const gatewayPort=await openPort(),origin=`http://127.0.0.1:${gatewayPort}`;
  child=spawn(process.execPath,[script],{cwd:root,env:{...process.env,
    STERLING_STATIC_ROOT:directory,STERLING_WEB_PORT:String(gatewayPort),
    STERLING_API_TARGET:`http://127.0.0.1:${backendPort}`,STERLING_CALLBACK_PORT:'0',
    STERLING_RELEASE_PROBE_KEY:path.join(directory,'probe.key')},stdio:'ignore'});
  let ready=false;
  for(let i=0;i<80;i++){
   try{if((await fetch(origin+'/__sterling_web_health')).ok){ready=true;break;}}catch{}
   await new Promise(resolve=>setTimeout(resolve,50));
  }
  assert.ok(ready,'gateway must start');
  await run({origin,setValid:value=>{valid=value;},probeFile:path.join(directory,'probe.key')});
 }finally{
  if(child && child.exitCode===null){child.kill('SIGTERM');await new Promise(resolve=>child.once('exit',resolve));}
  await new Promise(resolve=>backend.close(resolve));await rm(directory,{recursive:true,force:true});
 }
}

test('only the login document is public; every application document needs backend-verified session',{timeout:20000},async()=>harness(async({origin,setValid})=>{
 for(const p of ['/','/kite','/kite?page=orders','/tv','/radio',
   '/administration','/hub','/github','/settings','/unlisted-deep-link']){
   for(const method of ['GET','HEAD']){
     const result=await fetch(origin+p,{method,redirect:'manual'});
     assert.equal(result.status,302,`${method} ${p} must be restricted`);
     assert.ok(result.headers.get('location').startsWith('/login?next='),p);
     assert.equal(result.headers.get('cache-control'),'no-store');
   }
 }
 const login=await fetch(origin+'/login');assert.equal(login.status,200);
 assert.match(await login.text(),/PUBLIC LOGIN ONLY/);
 assert.doesNotMatch(await (await fetch(origin+'/login')).text(),/PROTECTED DOCUMENT/);
 for(const asset of ['/index.html','/%69ndex.html','/assets/app.js', '/manifest.json',
    '/sw.js','/sterling-build.json','/sterling-changelog.json', '/login.html']) {
   const denied=await fetch(origin+asset,{redirect:'manual'});
   assert.ok([404,302].includes(denied.status),`${asset} must not expose private bytes`);
   assert.doesNotMatch(await denied.text(),/PROTECTED DOCUMENT|release-metadata/);
 }
 assert.equal((await fetch(origin+'/login-qr.js')).status,200,'public QR helper must load');
 assert.equal((await fetch(origin+'/favicon.svg')).status,200,'public login icon must load');
 const spoof=await fetch(origin+'/administration',{headers:{authorization:`Bearer ${access}`,'x-user-id':'admin'},redirect:'manual'});
 assert.equal(spoof.status,302,'navigation cannot borrow arbitrary request headers');
 const signIn=await fetch(origin+'/api/v1/auth/login',{method:'POST'});
 assert.equal(signIn.status,200);assert.equal(signIn.headers.get('set-cookie'),null,'password alone never grants nav session');
 const mfa=await fetch(origin+'/api/v1/auth/mfa/verify',{method:'POST',body:'{}'});
 assert.equal(mfa.status,200);
 const setCookie=mfa.headers.get('set-cookie');
 assert.ok(setCookie?.includes('HttpOnly') && setCookie.includes('SameSite=Strict'));
 const cookie=setCookie.split(';')[0];
 for(const p of ['/','/index.html','/kite','/administration','/tv','/radio','/github','/unlisted-deep-link']){
  const accepted=await fetch(origin+p,{headers:{cookie},redirect:'manual'});
  assert.equal(accepted.status,200,p);
  assert.match(await accepted.text(),/PROTECTED DOCUMENT/);
  assert.match(accepted.headers.get('cache-control')||'',/no-store/);
 }
 const source=await fetch(origin+'/assets/app.js',{headers:{cookie}});
 assert.equal(source.status,200);assert.match(source.headers.get('cache-control')||'',/no-store/);
 const invalid=await fetch(origin+'/kite',{headers:{cookie:'sterling_nav_v1=forged.invalid.token'},redirect:'manual'});
 assert.equal(invalid.status,302);
 const noAPI=await fetch(origin+'/api/v1/kite/positions',{headers:{cookie}});
 assert.equal(noAPI.status,401,'navigation-only cookie cannot call trading APIs');
 setValid(false);
 assert.equal((await fetch(origin+'/kite',{headers:{cookie},redirect:'manual'})).status,302,'revocation must block navigation');
 setValid(true);
 const logout=await fetch(origin+'/__sterling_nav_logout',{method:'POST',headers:{cookie}});
 assert.equal(logout.status,204);assert.match(logout.headers.get('set-cookie'),/Max-Age=0/);
 const backendLogout=await fetch(origin+'/api/v1/auth/logout',{method:'POST',headers:{authorization:`Bearer ${access}`,cookie}});
 assert.equal(backendLogout.status,200);assert.match(backendLogout.headers.get('set-cookie'),/Max-Age=0/);
}));

test('MFA enrollment and token refresh also create session cookies, never password challenge',{timeout:20000},async()=>harness(async({origin})=>{
 for(const p of ['/api/v1/auth/mfa/enroll/confirm','/api/v1/auth/refresh']){
  const res=await fetch(origin+p,{method:'POST',body:'{}'});
  assert.equal(res.status,200,p);
  assert.match(res.headers.get('set-cookie')||'',/HttpOnly/,p);
 }
}));

function websocketResponse(origin,path,headers={}) {
 return new Promise((resolve,reject)=>{
  const socket=net.connect(Number(new URL(origin).port),'127.0.0.1');
  let answer='';
  socket.setTimeout(3000,()=>socket.destroy(Error('handshake timeout')));
  socket.on('connect',()=>{
   const req=['GET '+path+' HTTP/1.1','Host: 127.0.0.1',
    'Connection: Upgrade','Upgrade: websocket', 'Sec-WebSocket-Version: 13',
    'Sec-WebSocket-Key: c29tZS1yYW5kb20ta2V5IQ==',
    ...Object.entries(headers).map(([k,v])=>k+': '+v),'',''].join('\r\n');
   socket.write(req);
  });
  socket.on('data',data=>answer+=data.toString());
  socket.on('end',()=>resolve(answer));
  socket.on('error',reject);
 });
}

test('WebSocket upgrade requires an authenticated, unrevoked Sterling session',{timeout:20000},async()=>harness(async({origin,setValid})=>{
 assert.match(await websocketResponse(origin,'/api/v1/stream/ws'),/^HTTP\/1\.1 401/);
 assert.match(await websocketResponse(origin,'/api/v1/stream/ws',{'authorization':'Bearer forged.token.value'}),/^HTTP\/1\.1 401/);
 const mfa=await fetch(origin+'/api/v1/auth/mfa/verify',{method:'POST',body:'{}'});
 const cookie=mfa.headers.get('set-cookie').split(';')[0];
 assert.match(await websocketResponse(origin,'/api/v1/stream/ws',{cookie}),/^HTTP\/1\.1 101/);
 setValid(false);
 assert.match(await websocketResponse(origin,'/api/v1/stream/ws',{cookie}),/^HTTP\/1\.1 401/);
 setValid(true);
 assert.match(await websocketResponse(origin,'/api/v1/stream/ws',{'Authorization':`Bearer ${access}`}),/^HTTP\/1\.1 101/);
}));


test('release SHA requires a scoped, fresh HMAC proof at the public host',{timeout:20000},async()=>harness(async({origin,probeFile})=>{
 const key=Buffer.from((await readFile(probeFile,'utf8')).trim(),'hex');
 const signed=(path,seconds=Math.floor(Date.now()/1000))=>{
   const sig=createHmac('sha256',key).update(`${seconds}\nGET\n${path}`).digest('hex');
   return `${seconds}.${sig}`;
 };
 const publicHost={host:'www.sterlinghq.me'};
 const remote=async(route,probe='')=>new Promise((resolve,reject)=>{
   const url=new URL(origin+route);
   const req=http.get({hostname:url.hostname,port:url.port,path:url.pathname,
     headers:{...publicHost,...(probe?{'x-sterling-release-probe':probe}:{})}},res=>{
     let data='';res.on('data',part=>data+=part);res.on('end',()=>resolve({status:res.statusCode,json:()=>JSON.parse(data),text:()=>data}));
   });req.on('error',reject);
 });
 const openHealth=await remote('/__sterling_web_health');
 assert.equal(openHealth.status,200);
 assert.equal((await openHealth.json()).release_commit,undefined);
 const anonymousBuild=await remote('/sterling-build.json');
 assert.equal(anonymousBuild.status,404);
 const authorized=await remote('/__sterling_web_health',signed('/__sterling_web_health'));
 assert.equal((await authorized.json()).release_commit,'a'.repeat(40));
 const buildHeader=signed('/sterling-build.json');
 const built=await remote('/sterling-build.json',buildHeader);
 assert.equal(built.status,200);assert.equal((await built.json()).sha,'a'.repeat(40));
 assert.equal((await remote('/assets/app.js',buildHeader)).status,404);
 assert.equal((await remote('/api/v1/kite/positions',buildHeader)).status,401);
 const bad=await remote('/sterling-build.json',signed('/__sterling_web_health'));
 assert.equal(bad.status,404,'path-bound proof cannot retrieve other metadata');
 const stale=await remote('/__sterling_web_health',signed('/__sterling_web_health',Math.floor(Date.now()/1000)-120));
 assert.equal((await stale.json()).release_commit,undefined);
}));

test('verifiedNavigation retries once on transient auth probe stall or 503 while failing closed on 401',{timeout:20000},async()=>{
 const directory=await mkdtemp(path.join(tmpdir(),'sterling-nav-retry-'));
 let child;let mode='stall_once';let authCalls=0;
 const backend=http.createServer((req,res)=>{
  if(req.method==='GET'&&req.url==='/api/v1/auth/me'){
   authCalls++;
   if(mode==='stall_once'&&authCalls===1){setTimeout(()=>{if(!res.destroyed){res.writeHead(200);res.end('{}');}},600);return;}
   if(mode==='503_once'&&authCalls===1){res.writeHead(503);res.end('{}');return;}
   if(mode==='revoked'){res.writeHead(401);res.end('{}');return;}
   res.writeHead(200,{'content-type':'application/json'});res.end(JSON.stringify({user_id:'verified'}));return;
  }
  if(req.method==='POST'&&req.url==='/api/v1/auth/refresh'){
   res.writeHead(200,{'content-type':'application/json'});
   res.end(JSON.stringify({access_token:access,refresh_token:'refresh'}));return;
  }
  res.writeHead(401);res.end();
 });
 try{
  await mkdir(path.join(directory,'assets'));
  await writeFile(path.join(directory,'index.html'),'<html>PROTECTED DOCUMENT</html>');
  await writeFile(path.join(directory,'login.html'),'<html>PUBLIC LOGIN ONLY</html>');
  await writeFile(path.join(directory,'assets/app.js'),'console.log("ok");');
  await writeFile(path.join(directory,'sterling-build.json'),JSON.stringify({sha:'a'.repeat(40)}));
  const backendPort=await openPort();await new Promise(resolve=>backend.listen(backendPort,'127.0.0.1',resolve));
  const gatewayPort=await openPort(),origin=`http://127.0.0.1:${gatewayPort}`;
  child=spawn(process.execPath,[script],{cwd:root,env:{...process.env,
    STERLING_STATIC_ROOT:directory,STERLING_WEB_PORT:String(gatewayPort),
    STERLING_API_TARGET:`http://127.0.0.1:${backendPort}`,STERLING_CALLBACK_PORT:'0',
    STERLING_NAV_PROBE_TIMEOUT_MS:'120',
    STERLING_RELEASE_PROBE_KEY:path.join(directory,'probe.key')},stdio:'ignore'});
  for(let i=0;i<80;i++){try{if((await fetch(origin+'/__sterling_web_health')).ok)break;}catch{}await new Promise(r=>setTimeout(r,50));}
  const cookie=(await fetch(origin+'/api/v1/auth/refresh',{method:'POST',body:'{}'})).headers.get('set-cookie').split(';')[0];
  assert.equal((await fetch(origin+'/assets/app.js',{headers:{cookie}})).status,200);
  assert.equal(authCalls,2,'timeout once should retry and succeed');
  mode='503_once';authCalls=0;
  assert.equal((await fetch(origin+'/assets/app.js',{headers:{cookie}})).status,200);
  assert.equal(authCalls,2,'503 once should retry and succeed');
  mode='revoked';authCalls=0;
  assert.equal((await fetch(origin+'/assets/app.js',{headers:{cookie}})).status,404);
  assert.equal(authCalls,1,'401 revocation must fail immediately without retry');
 }finally{
  if(child&&child.exitCode===null){child.kill('SIGTERM');await new Promise(resolve=>child.once('exit',resolve));}
  await new Promise(resolve=>backend.close(resolve));await rm(directory,{recursive:true,force:true});
 }
});
