/** Actual app, auth and navigation; only the release offer and audio transport are fixtures. */
import fs from 'node:fs';import path from 'node:path';import {createRequire} from 'node:module';
const require=createRequire(new URL('../../frontend/package.json',import.meta.url));const {chromium,expect}=require('@playwright/test');
const base=process.env.UPDATE_BROWSER_URL||'http://127.0.0.1:5195';if(new URL(base).hostname!=='127.0.0.1')throw Error('Only disposable loopback verification is permitted.');
const sessions=JSON.parse(fs.readFileSync('/tmp/sterling-health-browser-session.json'));
const headers={Authorization:'Bearer '+sessions.sterling.token,'x-fixture-nonce':sessions.fixture_nonce};
const fixture=await fetch(base+'/api/v1/__acceptance_health_fixture__',{headers}).then(r=>r.json());if(!fixture.disposable||fixture.fixture_nonce!==sessions.fixture_nonce)throw Error('Fixture identity mismatch.');
const {probeHeaders}=await import('../release_probe_client.mjs');
const health=await fetch(base+'/sterling-build.json',{headers:probeHeaders('/sterling-build.json')}).then(r=>r.json());expect(health.sha).toMatch(/^[a-f0-9]{40}$/);
const offered=health.sha==='1'.repeat(40)?'2'.repeat(40):'1'.repeat(40);
const output=path.resolve(process.env.UPDATE_BROWSER_OUTPUT||'.runtime/acceptance-20261028/dynamic-update-browser');fs.mkdirSync(output,{recursive:true});
const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true});const results=[],errors=[];
async function open(width,workspace='/'){
 const context=await browser.newContext({viewport:{width,height:width<900?844:900},hasTouch:width<900});
 // The disposable fixture token is an MFA-complete access JWT, not a live account.
 // The private document gateway now also requires its HttpOnly navigation cookie.
 await context.addCookies([{name:'sterling_nav_v1',value:sessions.sterling.token,
   url:base,httpOnly:true,sameSite:'Strict'}]);
 await context.addInitScript(token=>{if(window===top)sessionStorage.setItem('sterling.auth.access',token);},sessions.sterling.token);
 const page=await context.newPage();page.on('pageerror',e=>errors.push(e.message));let navigations=0;page.on('framenavigated',frame=>{if(frame===page.mainFrame())navigations++;});
 await page.route('**/*',route=>['127.0.0.1','localhost'].includes(new URL(route.request().url()).hostname)?route.continue():route.abort());
 await page.route('**/sterling-build.json',route=>route.fulfill({json:{sha:offered}}));
 await page.clock.install();await page.goto(base+workspace);return {context,page,navigations:()=>navigations};
}
try{
 for(const width of [393,1440]){
  const state=await open(width);const {page,context}=state;await page.getByRole('heading',{name:'Choose your workspace'}).waitFor();
  await expect(page.getByTestId('sterling-release-update')).toBeVisible();await page.clock.runFor(21000);
  await expect.poll(state.navigations).toBe(2);await page.getByRole('heading',{name:'Choose your workspace'}).waitFor();
  await page.clock.runFor(40000);expect(state.navigations()).toBe(2);
  await page.screenshot({path:path.join(output,`updated-${width}.png`)});results.push({width,auto_reload:true,reload_loop_prevented:true});await context.close();
 }
 const state=await open(393,'/radio'),{page,context}=state;
 await page.route('https://update-fixture.example/tone.wav',route=>route.fulfill({body:fs.readFileSync('.runtime/acceptance-20261028/release-media-timing/tone.wav'),contentType:'audio/wav',headers:{'access-control-allow-origin':'*'}}));
 const frame=page.frameLocator('iframe[title="Sterling Radio player"]');await frame.locator('html[data-radio-ready=true]').waitFor({state:'attached'});
 await frame.locator('body').evaluate(()=>{const b=document.createElement('button');b.textContent='Play update fixture';b.style.cssText='position:fixed;inset:0 auto auto 0;z-index:999999';b.onclick=()=>{const a=document.getElementById('audio-engine');a.loop=true;window.startPlayback({id:'update-fixture',title:'Update fixture',kind:'radio',subtitle:'Controlled audio',streamUrl:'https://update-fixture.example/tone.wav',backupUrls:[]});};document.body.append(b);});
 await frame.getByRole('button',{name:'Play update fixture'}).click();await expect.poll(()=>frame.locator('#audio-engine').evaluate(a=>!a.paused)).toBe(true);
 await page.clock.runFor(30000);expect(state.navigations()).toBe(1);
 await frame.locator('body').press('k');await expect.poll(()=>frame.locator('#audio-engine').evaluate(a=>a.paused)).toBe(true);await page.clock.runFor(21000);await expect.poll(state.navigations).toBe(2);
 results.push({width:393,active_native_audio_preserved:true,paused_audio_auto_updates:true});await context.close();expect(errors).toEqual([]);
}catch(error){results.push({pass:false,error:String(error)});process.exitCode=1;}
finally{await browser.close();fs.writeFileSync(path.join(output,'results.json'),JSON.stringify({at:new Date().toISOString(),build:health.sha,scope:'Actual app, JWT, API and browser reload; synthetic release offer, controlled WAV, virtual clock; no production writes',results,errors},null,2)+'\n');}
console.log(JSON.stringify({results,errors}));
