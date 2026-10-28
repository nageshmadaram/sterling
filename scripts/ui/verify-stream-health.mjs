/** Real host -> opaque frame -> authenticated API -> durable SQLite -> worker. */
import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
const require=createRequire(new URL('../../frontend/package.json',import.meta.url));
const {chromium,expect}=require('@playwright/test');
const base=process.env.HEALTH_BROWSER_URL||'http://127.0.0.1:5198';
if(new URL(base).hostname!=='127.0.0.1')throw Error('Disposable loopback fixture required');
const session=JSON.parse(fs.readFileSync(process.env.HEALTH_BROWSER_SESSION||'/tmp/sterling-health-browser-session.json'));
const headers={Authorization:'Bearer '+session.sterling.token,'x-fixture-nonce':session.fixture_nonce};
const fixture=await fetch(base+'/api/v1/__acceptance_health_fixture__',{headers}).then(r=>r.json());
if(!fixture.disposable||fixture.fixture_nonce!==session.fixture_nonce)throw Error('Fixture identity mismatch');
const output=path.resolve(process.env.HEALTH_BROWSER_OUTPUT||'.runtime/stream-health-browser');fs.mkdirSync(output,{recursive:true});
const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true});
const results=[],errors=[];
try{
 const context=await browser.newContext({viewport:{width:393,height:844},hasTouch:true,reducedMotion:'reduce'});
 await context.addInitScript(token=>{if(window!==top)return;sessionStorage.setItem('sterling.auth.access',token);localStorage.setItem('sterling_theme','light');},session.sterling.token);
 const page=await context.newPage();page.on('pageerror',error=>errors.push(error.message));
 await page.route('**/*',route=>['127.0.0.1','localhost'].includes(new URL(route.request().url()).hostname)?route.continue():route.abort());
 await page.goto(base+'/radio');const frame=page.frameLocator('iframe[title="Sterling Radio player"]');await frame.locator('html[data-radio-ready=true]').waitFor({state:'attached',timeout:30000});
 await expect(page.getByRole('button',{name:'Switch workspace from Echo'})).toHaveText('Echo');
 await expect(page.locator('.account-menu-trigger')).not.toHaveText('☰');
 await frame.locator('body').evaluate(()=>{(window).eval(`
  appConfig.catalogSources=[
   {id:'audit-a',name:'Acceptance offline',kind:'stream',url:'https://health-fixture.example/offline-main',enabled:true},
   {id:'audit-b',name:'Acceptance offline',kind:'stream',url:'https://health-fixture.example/offline-backup',enabled:true},
   {id:'audit-c',name:'Acceptance recovery',kind:'stream',url:'https://health-fixture.example/main',enabled:true},
   {id:'audit-d',name:'Acceptance recovery',kind:'stream',url:'https://health-fixture.example/backup-working',enabled:true}
  ];appConfig.catalogSourcesVersion=window.SterlingRadioPresets.version;saveAppConfig();initRadioDirectory();
 `);});
 await expect.poll(()=>frame.locator('body').evaluate(()=>window.eval('MASTER_POOL.filter(s=>s.title==="Acceptance offline").length'))).toBe(2);
 await frame.locator('body').evaluate(()=>window.SterlingStreamHealth.open());
 const panel=frame.getByRole('dialog',{name:'Stream health'});await expect(panel).toBeVisible();
 await panel.getByRole('combobox',{name:'Stream list'}).selectOption('available');await panel.getByRole('searchbox',{name:'Find a stream'}).fill('Acceptance offline');
 const offline=panel.locator('article').filter({hasText:'Acceptance offline'}).first();await expect(offline).toBeVisible();await offline.getByRole('button',{name:'Check',exact:true}).click();
 await panel.getByRole('combobox',{name:'Stream list'}).selectOption('review');
 await expect(panel.locator('article').filter({hasText:'Acceptance offline'}).first()).toBeVisible({timeout:25000});
 const before=await fetch(base+'/api/v1/media/radio/health',{headers}).then(r=>r.json());expect(before.review.length).toBeGreaterThan(0);
 await page.screenshot({path:path.join(output,'radio-needs-review-light.png')});
 await panel.getByRole('button',{name:'Close stream health'}).click();await page.reload();
 await frame.locator('html[data-radio-ready=true]').waitFor({state:'attached',timeout:30000});
 await expect.poll(()=>frame.locator('body').evaluate(()=>window.eval('MASTER_POOL.filter(s=>s.title==="Acceptance offline").length'))).toBe(2);
 await frame.locator('body').evaluate(()=>window.SterlingStreamHealth.open());await expect(panel.locator('article').filter({hasText:'Acceptance offline'}).first()).toBeVisible({timeout:15000});
 await panel.locator('article').filter({hasText:'Acceptance offline'}).first().getByRole('button',{name:'Restore',exact:true}).click();
 await expect.poll(async()=>{const data=await fetch(base+'/api/v1/media/radio/health',{headers}).then(r=>r.json());return data.review.some(row=>row.key===before.review[0].key);}).toBe(false);
 // Move back to review, then prove that a successful worker check restores it.
 await panel.getByRole('combobox',{name:'Stream list'}).selectOption('available');await panel.getByRole('searchbox',{name:'Find a stream'}).fill('Acceptance offline');
 await panel.locator('article').filter({hasText:'Acceptance offline'}).first().getByRole('button',{name:'Move to review',exact:true}).click();
 await panel.getByRole('combobox',{name:'Stream list'}).selectOption('review');
 await expect(panel.locator('article').filter({hasText:'Acceptance offline'}).first()).toBeVisible();
 await fetch(base+'/api/v1/__acceptance_health_fixture__',{method:'POST',headers});
 await panel.locator('article').filter({hasText:'Acceptance offline'}).first().getByRole('button',{name:'Check',exact:true}).click();
 await expect.poll(async()=>{const data=await fetch(base+'/api/v1/__acceptance_health_fixture__',{headers}).then(r=>r.json());return data.events.some(event=>event.source==='offline-main'&&event.recovered);},{timeout:20000}).toBe(true);
 await expect.poll(async()=>{const data=await fetch(base+'/api/v1/media/radio/health',{headers}).then(r=>r.json());return data.review.some(row=>row.key===before.review[0].key);}).toBe(false);
 const final=await fetch(base+'/api/v1/media/radio/health',{headers}).then(r=>r.json());
 const probeReceipt=await fetch(base+'/api/v1/__acceptance_health_fixture__',{headers}).then(r=>r.json());
 expect(probeReceipt.probes).toContain('offline-main');expect(probeReceipt.probes).toContain('offline-backup');
 results.push({kind:'radio',all_failed_sources_checked:true,review_persisted_after_reload:true,manual_restore_persisted:true,recovery_rechecked:true,total:final.total,public_network_used:false});
 await context.close();
 // TV uses the same authenticated endpoints and shared health UI.
 const tv=await browser.newContext({viewport:{width:1440,height:900},reducedMotion:'reduce'});await tv.addInitScript(token=>{if(window===top)sessionStorage.setItem('sterling.auth.access',token);},session.sterling.token);
 const tvPage=await tv.newPage();await tvPage.route('**/*',route=>['127.0.0.1','localhost'].includes(new URL(route.request().url()).hostname)?route.continue():route.abort());await tvPage.goto(base+'/tv');
 const tf=tvPage.frameLocator('iframe[title="Sterling TV player"]');await tf.locator('#video-player').waitFor({state:'attached'});await expect(tvPage.getByRole('button',{name:'Switch workspace from Space'})).toHaveText('Space');
 expect(await tvPage.getByRole('button',{name:'Play first matching TV channel'}).count()).toBe(0);
 await tf.locator('body').evaluate(()=>window.SterlingStreamHealth.open());await expect(tf.getByRole('dialog',{name:'Stream health'})).toBeVisible();await tvPage.screenshot({path:path.join(output,'tv-health-desktop.png')});
 results.push({kind:'tv',shared_health_ui:true,search_has_no_play_button:true});await tv.close();
 expect(errors).toEqual([]);
}catch(error){results.push({pass:false,error:String(error)});process.exitCode=1;}
finally{await browser.close();fs.writeFileSync(path.join(output,'results.json'),JSON.stringify({at:new Date().toISOString(),scope:'Disposable actual API and SQLite; actual worker, synthetic probe adapter; no production writes or public network',results,errors},null,2)+'\n');}
console.log(JSON.stringify({results,errors}));
