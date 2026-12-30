import {test,expect} from '@playwright/test';
import {openStudio,nav} from './fixtures/arcNativeReview';
import {studioGammaFixture} from './fixtures/studioStrategy';
import {mkdir,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {compareDesignView} from './studio-reference/compare.mjs';
for(const layout of ['classic','new'] as const)for(const width of [320,390,1440])for(const outcome of ['partial','failed'])test(`Gamma history ${layout} ${width} ${outcome}`,async({page})=>{
 await page.setViewportSize({width,height:900});const fixture=studioGammaFixture();const day='2026-12-17';let starts=0,polls=0,complete=false;const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));const writes:string[]=[];
 const saved={...fixture.snapshot,day,historical:true,recorded:false,source:'historical_replay',replay:{complete:false,resolution:'1minute_ohlcv_proxy'},replay_available:true,candidates:[{...fixture.signal,source:'historical_replay',snapshot:{historical_replay:true,execution_eligible:false}}],coverage:['One contract has no complete option/OI history.'],history_days:[],scan:{issue:'One contract has no complete option/OI history.'}};
 await openStudio(page,'light','ready',layout,async()=>{
  await page.route('**/api/v1/config/gamma-move/snapshot**',r=>r.fulfill({json:new URL(r.request().url()).searchParams.has('day')?{...saved,recorded:complete,replay_available:!complete,replay:{complete,retained_observations:!complete && outcome==='partial',resolution:'1minute_ohlcv_proxy'},scan:complete?{}:saved.scan,coverage:complete?[]:saved.coverage}:{...fixture.snapshot,candidates:[],history_days:[],scan:{issue:'ADANIENSOL/BREAKDOWN-PE: incomplete historical option candles/OI (HISTORICAL_OPTION_BUILD_OBSERVATION_UNAVAILABLE)'}}}));
  await page.route('**/api/v1/config/gamma-move/history/replay',r=>{starts++;polls=0;expect(r.request().postDataJSON().background).toBe(true);return r.fulfill({status:202,json:{job_id:`job-${starts}`,day,state:'queued'}});});
  await page.route('**/api/v1/config/gamma-move/history/replay/status?*',r=>{polls++;const state=polls<2?'running':starts===1?outcome:'complete';if(state==='complete')complete=true;return r.fulfill({json:{day,job_id:`job-${starts}`,state,message:'Broker history unavailable. Saved rows retained.'}});});
 });
 page.on('request',r=>{if(!['GET','HEAD','OPTIONS'].includes(r.method())&&r.url().includes('/api/')&&!['/api/v1/auth/preferences','/api/v1/config/gamma-move/history/replay'].includes(new URL(r.url()).pathname))writes.push(r.method()+' '+new URL(r.url()).pathname);});
 await nav(page,'dashboard');await page.evaluate(()=>dispatchEvent(new CustomEvent('stellar-workbench-view',{detail:'signals'})));await page.getByRole('tablist',{name:'Signal engine',exact:true}).getByRole('tab',{name:/Gamma Unwind/}).click();
 const dest=`/tmp/arc-gamma-recovery-preservation-review/${layout}-${width}-${outcome}`;await mkdir(dest,{recursive:true});const reference=await page.context().newPage();const reports:unknown[]=[];
 async function capture(id:string,design='gamma'){reports.push({id,comparison:await compareDesignView(page,{referenceURL:pathToFileURL(resolve(process.env.ARC_DESIGN_ATLAS!,'prototype.html')).href+`?screen=${design}`,width,height:900,dest:`${dest}/${id}`,referencePage:reference})});}
 const trigger=page.getByRole('button',{name:'Gamma history and coverage',exact:true});await expect(trigger).toBeVisible();await capture('coverage-unavailable');await trigger.click();let dialog=page.getByRole('dialog',{name:'Gamma history and coverage',exact:true});await expect(dialog).toBeVisible();await dialog.getByLabel('Gamma history date').fill(day);
 await expect(dialog.getByText(`Loading historical signals for ${day}…`,{exact:true})).toBeVisible();await capture('history-loading','gamma-history');
 if(outcome==='partial'){await expect(dialog.getByText('Showing saved observations. The latest rebuild was incomplete; trading stays disabled.',{exact:true})).toBeVisible();}else await expect(dialog.getByRole('alert').filter({hasText:'Historical load failed'})).toContainText('Historical load failed');
 const retry=dialog.getByRole('button',{name:'Retry historical day',exact:true});await expect(retry).toBeEnabled();await expect(page.locator('.kite-notification-toast[data-context=history]').first()).not.toBeVisible();await capture('history-'+outcome,'gamma-history');await page.keyboard.press('Escape');await expect(trigger).toBeFocused();await expect(page.locator('.stellar-app')).not.toHaveAttribute('inert','');
 await expect(page.getByRole('button',{name:/Execute Gamma Unwind/}).first()).toBeDisabled();await trigger.click();dialog=page.getByRole('dialog',{name:'Gamma history and coverage',exact:true});await dialog.getByRole('button',{name:'Retry historical day',exact:true}).click();
 await expect(dialog.getByText('Partial history. Some contract data is unavailable; saved rows remain read-only.',{exact:true})).not.toBeVisible();await expect(dialog.getByRole('button',{name:'Retry historical day',exact:true})).toHaveCount(0);await capture('history-restored','gamma-history');await page.keyboard.press('Escape');
 expect(starts).toBe(2);expect(errors).toEqual([]);expect(writes).toEqual([]);await writeFile(`${dest}/report.json`,JSON.stringify({reports,starts,polls,writes,errors},null,2));await reference.close();
});
