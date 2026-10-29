/** Controlled cold/warm startup audit against a disposable real Sterling API. */
import {createRequire} from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
const require=createRequire(new URL('../../frontend/package.json',import.meta.url));
const {chromium}=require('@playwright/test');
const base=process.env.STARTUP_BASE||'http://127.0.0.1:5195';
const output=path.resolve(process.env.STARTUP_OUTPUT||'.runtime/startup-refinement/before');fs.mkdirSync(output,{recursive:true});
const sessions=JSON.parse(fs.readFileSync(process.env.STARTUP_SESSION||'/tmp/sterling-health-browser-session.json'));
const marker=await fetch(base+'/api/v1/__acceptance_health_fixture__',{headers:{Authorization:'Bearer '+sessions.sterling.token,'x-fixture-nonce':sessions.fixture_nonce}}).then(r=>r.json());
if(!marker.disposable||marker.fixture_nonce!==sessions.fixture_nonce)throw Error('Disposable fixture required');
const browser=await chromium.launch({headless:true,executablePath:'/usr/bin/google-chrome'}),results=[];
try{
 for(const width of [393,1440])for(const routeName of ['radio','tv','administration','kite'])for(let sample=0;sample<Number(process.env.STARTUP_SAMPLES||3);sample++){
  const context=await browser.newContext({viewport:{width,height:width<900?844:900},hasTouch:width<900});
  await context.addInitScript(token=>{if(window===window.top)sessionStorage.setItem('sterling.auth.access',token);},sessions[routeName==='administration'?'admin':'sterling'].token);
  await context.addInitScript(()=>{
   if(window!==window.top)return;
   window.__startupObserved={statuses:[],shifts:0,reveals:0,icon_instances:0};
   new PerformanceObserver(list=>{for(const e of list.getEntries())if(!e.hadRecentInput)window.__startupObserved.shifts+=e.value;}).observe({type:'layout-shift',buffered:true});
   let previous='',wasReady=false;const sample=()=>{const ready=document.documentElement.dataset.startup==='ready';if(ready&&!wasReady)window.__startupObserved.reveals++;wasReady=ready;window.__startupObserved.icon_instances=Math.max(window.__startupObserved.icon_instances,document.querySelectorAll('#sterling-startup').length);const text=[...document.querySelectorAll('[role=status],.session-restore-copy')].filter(el=>el.getBoundingClientRect().width&&!el.closest('[inert]')&&getComputedStyle(el).visibility!=='hidden').map(el=>el.textContent?.trim()).filter(Boolean).join(' | ');if(text&&text!==previous)window.__startupObserved.statuses.push({ms:performance.now(),text});previous=text;requestAnimationFrame(sample);};requestAnimationFrame(sample);
  });
  await context.route('**/*',async route=>{
   const url=new URL(route.request().url());
   if(url.origin!==base){if(url.hostname==='telegram.org')await new Promise(r=>setTimeout(r,500));return route.abort();}
   if(url.pathname.startsWith('/api/'))await new Promise(r=>setTimeout(r,80));
   return route.continue();
  });
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
  for(const mode of ['cold','warm']){
   const calls=[];const onRequest=r=>{if(new URL(r.url()).pathname.startsWith('/api/'))calls.push(new URL(r.url()).pathname);};page.on('request',onRequest);
   await page.goto(base+'/'+routeName,{waitUntil:'domcontentloaded'});
   if(routeName==='radio')await page.frameLocator('iframe[title="Sterling Radio player"]').locator('html[data-radio-ready=true]').waitFor({timeout:30000});
   else if(routeName==='tv')await page.frameLocator('iframe[title="Sterling TV player"]').locator('html:not(.tv-booting) #tv-mobile-shell').waitFor({state:'attached',timeout:30000});
   else if(routeName==='administration')await page.locator('.directory-person').first().waitFor({timeout:30000});
   else await page.locator('[data-testid=kite-workspace]').waitFor({timeout:30000});
   if(await page.locator('#sterling-startup').count())await page.locator('html[data-startup=ready]').waitFor({state:'attached',timeout:30000});
   const receipt=await page.evaluate(()=>({...window.__startupObserved,ready_ms:performance.now(),navigation:performance.getEntriesByType('navigation')[0].toJSON(),resources:performance.getEntriesByType('resource').map(r=>({name:new URL(r.name).pathname,duration:r.duration,bytes:r.transferSize})),overflow:document.documentElement.scrollWidth>innerWidth+2}));
   results.push({width,route:routeName,sample,mode,...receipt,auth_me_requests:calls.filter(p=>p==='/api/v1/auth/me').length,calls,errors});
   if(sample===0&&mode==='cold')await page.screenshot({path:path.join(output,`${routeName}-${width}.png`)});
   page.off('request',onRequest);
  }
  await context.close();console.log(width,routeName,sample,'complete');
 }
}finally{await browser.close();fs.writeFileSync(path.join(output,'results.json'),JSON.stringify({scope:'Actual disposable API and built app. API requests add 80ms latency; external requests blocked, with 500ms delay before rejecting the former blocking Telegram script. Chrome cold/warm contexts; no phone or production-latency claim.',results},null,2));}
