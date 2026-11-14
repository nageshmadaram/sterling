/** Real Chromium, mock-only backend. No broker connections, trades or live credentials. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {createRequire} from 'node:module';
import {mkdtemp,mkdir,rm,copyFile,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import net from 'node:net';
import http from 'node:http';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const require=createRequire(path.join(root,'frontend/package.json'));
const {chromium}=require('@playwright/test');
const part=value=>Buffer.from(JSON.stringify(value)).toString('base64url');
const token=[part({alg:'HS256',typ:'JWT'}),part({mfa:true,exp:Math.floor(Date.now()/1000)+1200,sub:'test-only'}),'opaque-test-signature'].join('.');
async function port(){const s=net.createServer();await new Promise(ok=>s.listen(0,'127.0.0.1',ok));const p=s.address().port;await new Promise(ok=>s.close(ok));return p;}
async function fixture(run){
 const dist=await mkdtemp(path.join(tmpdir(),'sterling-chromium-auth-'));
 let gateway, browser;
 let active=true, logins=0, verifications=0, enrollment=false;
 const backend=http.createServer((req,res)=>{
  const json=(status,payload)=>{res.writeHead(status,{'content-type':'application/json','cache-control':'no-store'});res.end(JSON.stringify(payload));};
  if(req.url==='/api/v1/auth/login'&&req.method==='POST'){logins++;return json(200,{requires_totp:true,setup_required:enrollment,challenge_token:'non-login-challenge'});}
  if(req.url==='/api/v1/auth/mfa/enroll/start'&&req.method==='POST')return json(200,{secret:'TESTTEST',otpauth_uri:'otpauth://totp/Sterling%3Atest?secret=TESTTEST&issuer=Sterling'});
  if(req.url==='/api/v1/auth/mfa/enroll/confirm'&&req.method==='POST'){verifications++;return json(200,{session:{access_token:token,refresh_token:'refresh-test'},recovery_codes:['0'.repeat(24)]});}
  if(req.url==='/api/v1/auth/mfa/verify'&&req.method==='POST'){verifications++;return json(200,{access_token:token,refresh_token:'refresh-test'});}
  if(req.url==='/api/v1/auth/refresh'&&req.method==='POST')return active?json(200,{access_token:token,refresh_token:'refresh-test'}):json(401,{detail:'Revoked session'});
  if(req.url==='/api/v1/auth/me')return json(active&&req.headers.authorization===`Bearer ${token}`?200:401,{user_id:'synthetic'});
  return json(401,{detail:'Authorization required'});
 });
 try {
  await mkdir(path.join(dist,'assets'));
  for(const file of ['login.html','login-qr.js','favicon.svg'])await copyFile(path.join(root,'frontend/public',file),path.join(dist,file));
  await writeFile(path.join(dist,'index.html'),'<html><body><div id="root">Protected Sterling</div><script src="/assets/private.js"></script></body></html>');
  await writeFile(path.join(dist,'assets/private.js'),'document.querySelector("#root").textContent="PRIVATE APP LOADED";');
  const be=await port();await new Promise(ok=>backend.listen(be,'127.0.0.1',ok));
  const web=await port(),origin=`http://127.0.0.1:${web}`;
  gateway=spawn(process.execPath,[path.join(root,'scripts/serve_frontend.mjs')],{cwd:root,stdio:'ignore',env:{...process.env,STERLING_STATIC_ROOT:dist,STERLING_WEB_PORT:String(web),STERLING_API_TARGET:`http://127.0.0.1:${be}`,STERLING_RELEASE_PROBE_KEY:path.join(dist,'probe.key'),STERLING_CALLBACK_PORT:'0'}});
  for(let i=0;i<70;i++){try{if((await fetch(origin+'/__sterling_web_health')).ok)break;}catch{}await new Promise(ok=>setTimeout(ok,50));}
  browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true,args:['--no-sandbox']});
  await run({browser,origin,setActive:value=>{active=value;},setEnrollment:value=>{enrollment=value;},stats:()=>({logins,verifications})});
 }finally{
  if(browser)await browser.close();
  if(gateway&&gateway.exitCode===null){gateway.kill('SIGTERM');await new Promise(ok=>gateway.once('exit',ok));}
  await new Promise(ok=>backend.close(ok));await rm(dist,{recursive:true,force:true});
 }
}

test('Chromium: deep-link authentication completes only after MFA, then revocation denies every private page',{timeout:30000},async()=>fixture(async({browser,origin,setActive,stats})=>{
 const context=await browser.newContext();const page=await context.newPage(),loaded=[];
 page.on('request',request=>loaded.push(new URL(request.url()).pathname));
 await page.goto(origin+'/administration');
 await page.locator('#username').waitFor();
 assert.equal(new URL(page.url()).pathname,'/login');
 assert.equal(loaded.some(p=>p.startsWith('/assets/')),false,'no private JS before sign-in');
 await page.fill('#username','synthetic-user');await page.fill('#password','test-only-password');
 await page.locator('#password-form button[type=submit]').click();
 await page.locator('#mfa-form:not([hidden])').waitFor();
 assert.equal(stats().logins,1);
 assert.equal((await context.cookies()).some(c=>c.name==='sterling_nav_v1'),false,'password alone must not issue document authorization');
 assert.equal(loaded.some(p=>p.startsWith('/assets/')),false);
 await page.fill('#code','123456');await page.locator('#mfa-form button[type=submit]').click();
 await page.getByText('PRIVATE APP LOADED').waitFor();
 assert.equal(new URL(page.url()).pathname,'/administration');
 const cookie=(await context.cookies()).find(c=>c.name==='sterling_nav_v1');
 assert.ok(cookie?.httpOnly&&cookie.sameSite==='Strict','session is HttpOnly and SameSite Strict');
 assert.equal(stats().verifications,1);
 assert.ok(loaded.some(p=>p==='/assets/private.js'));
 await page.goto(origin+'/kite');await page.getByText('PRIVATE APP LOADED').waitFor();
 setActive(false);
 await page.goto(origin+'/administration');await page.locator('#username').waitFor();
 assert.equal(new URL(page.url()).pathname,'/login','revoked session must no longer navigate to app');
 await context.close();
}));

test('Chromium: new user enrollment requires OTP and displays one-time recovery codes',{timeout:30000},async()=>fixture(async({browser,origin,setEnrollment})=>{
 setEnrollment(true);
 const context=await browser.newContext();const page=await context.newPage();
 await page.goto(origin+'/login');await page.fill('#username','new-user');await page.fill('#password','test-only-password');
 await page.locator('#password-form button[type=submit]').click();
 await page.locator('#setup:not([hidden])').waitFor();
 assert.equal(await page.locator('#setup-key').inputValue(),'TESTTEST');
 await page.fill('#code','987654');await page.locator('#mfa-form button[type=submit]').click();
 await page.locator('#recovery:not([hidden])').waitFor();
 assert.match(await page.locator('#recovery-codes').innerText(),/^0{24}$/);
 assert.equal(new URL(page.url()).pathname,'/login','recovery codes must be shown before navigation');
 await page.locator('#finish').click();await page.getByText('PRIVATE APP LOADED').waitFor();
 await context.close();
}));
