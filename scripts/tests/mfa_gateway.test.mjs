import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp, rm, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import net from 'node:net';
import http from 'node:http';
import {fileURLToPath} from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const gatewayScript = path.join(root, 'scripts/serve_frontend.mjs');

async function port() {
  const listener = net.createServer();
  await new Promise((resolve,reject)=>{
    listener.once('error',reject);
    listener.listen(0,'127.0.0.1',resolve);
  });
  const value=listener.address().port;
  await new Promise(resolve=>listener.close(resolve));
  return value;
}

async function ready(origin, child) {
  for (let i=0;i<90;i++) {
    if (child.exitCode!==null) throw Error('gateway terminated unexpectedly');
    try {
      const response=await fetch(origin+'/__sterling_web_health', {
        signal:AbortSignal.timeout(250),
      });
      if (response.ok) return;
    } catch { /* not bound yet */ }
    await new Promise(resolve=>setTimeout(resolve,65));
  }
  throw Error('isolated gateway was not ready');
}

test('MFA challenge endpoints reach backend without a bearer; protected APIs stay denied', {timeout:20000}, async () => {
  const directory=await mkdtemp(path.join(tmpdir(),'sterling-mfa-gateway-'));
  let child;
  const upstream=http.createServer((req,res)=>{
    // An isolated fake backend proves what the gateway forwards, without any
    // broker, credentials, real database or production network access.
    res.writeHead(202,{'content-type':'application/json'});
    res.end(JSON.stringify({reached_backend:true,method:req.method,path:req.url}));
  });
  try {
    await writeFile(path.join(directory,'index.html'),'<html>Sterling</html>');
    await writeFile(path.join(directory,'sterling-build.json'),JSON.stringify({sha:'a'.repeat(40)}));
    const backendPort=await port();
    await new Promise((resolve,reject)=>{
      upstream.once('error',reject);
      upstream.listen(backendPort,'127.0.0.1',resolve);
    });
    const gatewayPort=await port();
    const origin=`http://127.0.0.1:${gatewayPort}`;
    child=spawn(process.execPath,[gatewayScript],{
      cwd:root,
      env:{...process.env,STERLING_WEB_PORT:String(gatewayPort),STERLING_API_TARGET:`http://127.0.0.1:${backendPort}`,
        STERLING_STATIC_ROOT:directory,STERLING_CALLBACK_PORT:'0'},
      stdio:'ignore',
    });
    await ready(origin,child);
    for (const suffix of ['enroll/start','enroll/confirm','verify']) {
      const endpoint=`/api/v1/auth/mfa/${suffix}`;
      for (const method of ['POST','OPTIONS']) {
        const response=await fetch(origin+endpoint,{
          method,headers:{'content-type':'application/json'},
          ...(method==='POST'?{body:JSON.stringify({challenge_token:'invalid'})}:{})
        });
        assert.equal(response.status,202,`${method} ${endpoint} blocked before FastAPI`);
        assert.deepEqual(await response.json(),{reached_backend:true,method,path:endpoint});
      }
      for (const method of ['GET','PUT','DELETE']) {
        const response=await fetch(origin+endpoint,{method});
        assert.equal(response.status,401,`${method} ${endpoint} must not bypass proxy guard`);
        assert.match((await response.json()).detail,/Sign in to Sterling/);
      }
    }
    for (const denied of ['/api/v1/auth/mfa/reset','/api/v1/auth/mfa/enroll/start/extra',
      '/api/v1/auth/mfa/enroll/startup','/api/v1/auth/me','/api/v1/kite/positions']) {
      const response=await fetch(origin+denied,{method:'POST',headers:{'content-type':'application/json'},body:'{}'});
      assert.equal(response.status,401,`${denied} must remain protected`);
    }
    const login=await fetch(origin+'/api/v1/auth/login',{method:'POST',body:'username=x&password=x'});
    assert.equal(login.status,202,'password login should remain available');
  } finally {
    if (child && child.exitCode===null) {
      child.kill('SIGTERM');
      await Promise.race([
        new Promise(resolve=>child.once('exit',resolve)),
        new Promise(resolve=>setTimeout(resolve,2000)),
      ]);
      if (child.exitCode===null && child.signalCode===null) child.kill('SIGKILL');
    }
    await new Promise(resolve=>upstream.close(resolve));
    await rm(directory,{recursive:true,force:true});
  }
});
