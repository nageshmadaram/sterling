/** Read-only responsiveness profile: long tasks, DOM size and click-to-frame latency. */
import fs from 'node:fs';import{createRequire}from'node:module';const require=createRequire(new URL('../../frontend/package.json',import.meta.url)),{chromium,expect}=require('@playwright/test');
const base=process.env.PROFILE_BASE||JSON.parse(fs.readFileSync('.runtime/stack/status.json')).app_url;
const sessions=JSON.parse(fs.readFileSync('/tmp/sterling-verification-session.json'));const output=process.env.PROFILE_OUTPUT||'.runtime/responsiveness/before.json';
const browser=await chromium.launch({headless:true,executablePath:'/usr/bin/google-chrome'});const results=[];
try{for(const width of[393,1440])for(const kind of['radio','tv','kite','administration']){
 const context=await browser.newContext({viewport:{width,height:width<900?844:900},hasTouch:width<900});
 await context.addInitScript(t=>{if(window===top)sessionStorage.setItem('sterling.auth.access',t);},sessions[kind==='administration'?'admin':'sterling'].token);
 await context.addInitScript(()=>{window.__perfTasks=[];try{new PerformanceObserver(list=>{for(const e of list.getEntries())window.__perfTasks.push({at:e.startTime,ms:e.duration});}).observe({type:'longtask',buffered:true});}catch{}});
 await context.route('**/*',async route=>{const r=route.request(),u=new URL(r.url());if(!['GET','HEAD','OPTIONS'].includes(r.method())&&!/\/api\/v1\/media\/(radio|tv)\/access$/.test(u.pathname)){if(u.pathname==='/api/v1/auth/preferences')return route.fulfill({json:{initialized:true,values:r.postDataJSON()?.values||{}}});return route.abort();}if(/\.(m3u8|mp3|aac)(\?|$)/i.test(u.pathname))return route.abort();return route.continue();});
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));const cdp=await context.newCDPSession(page);await cdp.send('Emulation.setCPUThrottlingRate',{rate:4});
 await page.goto(base+'/'+kind,{waitUntil:'domcontentloaded'});await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:60000});
 await page.waitForTimeout(Number(process.env.PROFILE_WAIT_MS||18000));
 const frames=[];for(const frame of page.frames()){
  try{frames.push(await frame.evaluate(()=>({kind:window===top?'shell':location.pathname,dom:document.querySelectorAll('*').length,heap:performance.memory?.usedJSHeapSize,longTasks:window.__perfTasks||[],catalogue:typeof MASTER_POOL!=='undefined'?MASTER_POOL.length:typeof allChannels!=='undefined'?allChannels.length:0})));}catch{}
 }
 const latencies=[];for(let i=0;i<5;i++)latencies.push(await page.evaluate(()=>new Promise(resolve=>{const at=performance.now();requestAnimationFrame(()=>resolve(performance.now()-at));})));
 // Account open/close uses the same global shell on every media/admin page.
 const menu=page.getByRole('button',{name:'Menu',exact:true});if(await menu.count())for(let i=0;i<3;i++){const at=Date.now();await menu.click();await expect(page.getByRole('dialog',{name:'Account and navigation'})).toBeVisible();latencies.push(Date.now()-at);await page.getByRole('button',{name:'Close menu',exact:true}).click();}
 results.push({width,kind,frames,input_frame_ms:latencies,errors});console.log(width,kind,'tasks',frames.map(f=>[f.kind,f.longTasks.length,Math.round(Math.max(0,...f.longTasks.map(t=>t.ms))),f.catalogue,f.dom]));await context.close();
}}finally{await browser.close();fs.writeFileSync(output,JSON.stringify({scope:'4x CPU slowdown, actual public API reads, external catalogue/artwork GETs enabled, streams and non-admission writes blocked. Not a physical device benchmark.',results},null,2)+'\n');}
