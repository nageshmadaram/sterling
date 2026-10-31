import assert from 'node:assert/strict';
import http from 'node:http';
import net from 'node:net';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {test} from 'node:test';
import {fileURLToPath} from 'node:url';

const host='127.0.0.1';
const aliasScript=fileURLToPath(new URL('../serve_release_alias.mjs',import.meta.url));
async function freePort(){
  const s=http.createServer();
  s.listen(0,host);
  await once(s,'listening');
  const port=s.address().port;
  await new Promise(resolve=>s.close(resolve));
  return port;
}
async function ready(port){
  for(let attempt=0;attempt<100;attempt++){
    try { const r=await fetch('http://'+host+':'+port+'/__sterling_web_health');return r; }
    catch { await new Promise(resolve=>setTimeout(resolve,40)); }
  }
  throw new Error('Alias process never started');
}
test('dev alias and published gateway share bytes, health and API boundaries',async t=>{
  const gateway=http.createServer((req,res)=>{
    if(req.url==='/__sterling_web_health'){
      res.setHeader('Cache-Control','no-store');
      return res.end(JSON.stringify({service:'sterling-web',ready:true,release_commit:'a'.repeat(40)}));
    }
    if(req.url==='/api/v1/private' && req.headers.authorization!=='Bearer test') {
      res.writeHead(401,{'Cache-Control':'no-store'});
      return res.end('Denied by gateway');
    }
    if(req.url==='/tv' || req.url==='/radio' || req.url==='/assets/app.js'){
      res.setHeader('Cache-Control','no-store');
      res.setHeader('X-Content-Type-Options','nosniff');
      return res.end(req.method==='HEAD'?'':'same release bytes '+req.url);
    }
    res.statusCode=404;res.end('not found');
  });
  gateway.on('upgrade',(req,socket)=>{
    socket.end('HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n\r\n');
  });
  gateway.listen(0,host);
  await once(gateway,'listening');
  const gatewayPort=gateway.address().port;
  let aliasPort=await freePort();
  while(aliasPort===gatewayPort)aliasPort=await freePort();
  const proc=spawn(process.execPath,[aliasScript],{
    env:{...process.env,STERLING_RELEASE_ALIAS_PORT:String(aliasPort),STERLING_WEB_PORT:String(gatewayPort)},
    stdio:['ignore','pipe','pipe']
  });
  t.after(async()=>{
    if(proc.exitCode===null){proc.kill('SIGTERM');await Promise.race([once(proc,'exit'),new Promise(r=>setTimeout(r,800))]);}
    await new Promise(resolve=>gateway.close(resolve));
  });
  const base='http://'+host+':'+aliasPort;
  const direct='http://'+host+':'+gatewayPort;
  const health=await ready(aliasPort);
  assert.equal(health.status,200);
  assert.equal(health.headers.get('X-Sterling-URL-Mode'),'published-alias');
  assert.deepEqual(await health.json(),await(await fetch(direct+'/__sterling_web_health')).json());
  for(const path of ['/tv','/radio','/assets/app.js']){
    const first=await fetch(base+path),second=await fetch(direct+path);
    assert.equal(first.status,second.status);
    assert.equal(await first.text(),await second.text());
    assert.equal(first.headers.get('Cache-Control'),second.headers.get('Cache-Control'));
  }
  assert.equal((await fetch(base+'/api/v1/private')).status,401);
  assert.equal((await fetch(base+'/api/v1/private',{headers:{Authorization:'Bearer test'}})).status,404);
  assert.equal((await fetch(base+'/tv',{method:'HEAD'})).status,200);
  const socket=net.connect(aliasPort,host);
  await once(socket,'connect');
  socket.write('GET /api/v1/stream/ws HTTP/1.1\r\nHost: '+host+':'+aliasPort+'\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: dGVzdA==\r\nSec-WebSocket-Version: 13\r\n\r\n');
  const [data]=await once(socket,'data');
  assert.match(data.toString(),/101 Switching Protocols/);
  socket.destroy();
  await new Promise(resolve=>gateway.close(resolve));
  const offline=await fetch(base+'/tv');
  assert.equal(offline.status,503);
  assert.match(await offline.text(),/Published Sterling frontend unavailable/);
});
