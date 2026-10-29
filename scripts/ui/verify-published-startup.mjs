/** Read-only public startup receipt. Short-lived sessions remain outside output. */
import fs from 'node:fs';import path from'node:path';import{createRequire}from'node:module';
const require=createRequire(new URL('../../frontend/package.json',import.meta.url)),{chromium,expect}=require('@playwright/test');
const state=JSON.parse(fs.readFileSync('.runtime/stack/status.json')),sessions=JSON.parse(fs.readFileSync('/tmp/sterling-verification-session.json'));const base=state.app_url;
const browser=await chromium.launch({headless:true,executablePath:'/usr/bin/google-chrome'}),results=[];
try{
 for(const width of [393,1440])for(const kind of ['radio','tv']){
  const context=await browser.newContext({viewport:{width,height:width<900?844:900}});await context.addInitScript(t=>{if(window===top)sessionStorage.setItem('sterling.auth.access',t);},sessions.sterling.token);
  await context.route('**/api/v1/**',route=>{const r=route.request(),p=new URL(r.url()).pathname;if(['GET','HEAD','OPTIONS'].includes(r.method())||/^\/api\/v1\/media\/(radio|tv)\/access$/.test(p))return route.continue();if(p==='/api/v1/auth/preferences')return route.fulfill({json:{initialized:true,values:r.postDataJSON()?.values||{}}});return route.abort();});
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
  for(const reload of [0,1]){
   await page.goto(base+'/'+kind,{waitUntil:'domcontentloaded'});
   await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:45000});
   await expect(page.getByTestId('sterling-'+kind+'-workspace')).toHaveAttribute('aria-busy','false');
   await expect(page.locator('#sterling-startup')).toBeHidden();
   const metrics=await page.evaluate(()=>({ready_ms:performance.getEntriesByName('sterling-ui-ready')[0]?.startTime,icon_count:document.querySelectorAll('#sterling-startup').length,overflow:document.documentElement.scrollWidth>innerWidth+2}));
   expect(metrics.icon_count).toBe(1);expect(metrics.overflow).toBe(false);results.push({width,kind,mode:reload?'repeat':'fresh-browser',...metrics,within_two_seconds:Number(metrics.ready_ms)<=2000,errors:[...errors],passed:!errors.length});
  }
  await context.close();
 }
 expect(results.every(r=>r.passed)).toBe(true);
}finally{await browser.close();fs.writeFileSync(path.resolve(process.env.PUBLIC_STARTUP_OUTPUT||'.runtime/startup-refinement/public-startup.json'),JSON.stringify({at:new Date().toISOString(),origin:base,scope:'Public origin, actual authenticated API reads/media admission; all other writes blocked, preference writes fulfilled locally. Each workspace/width starts in a fresh browser context, followed by one repeat with its browser cache. Network/browser elapsed times are observations, not a controlled phone benchmark.',results},null,2)+'\n');}
console.log(JSON.stringify(results));
