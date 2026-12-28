import {test,expect} from '@playwright/test';
import {mkdir,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {openStudio,nav} from './fixtures/arcNativeReview';
import {compareDesignView} from './studio-reference/compare.mjs';
const root='test-results/arc-signal-polish';
for(const layout of ['new','classic'] as const)for(const width of [390,1440])for(const tone of ['light','dark'])test(`ARC disabled engine typography ${layout} ${tone} ${width}`,async({page})=>{
 const height=width===390?844:900;await page.setViewportSize({width,height});let writes=0;const errors:string[]=[];
 await openStudio(page,tone,'ready',layout);page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(!['GET','HEAD','OPTIONS'].includes(r.method())&&r.url().includes('/api/'))writes++;});
 await nav(page,'dashboard');await page.evaluate(()=>dispatchEvent(new CustomEvent('stellar-workbench-view',{detail:'signals'})));
 const engines=page.getByRole('tablist',{name:'Signal engine',exact:true});await expect(engines).toBeVisible();await engines.getByRole('tab',{name:/SuperTrend/}).click();
 const off=page.locator('.su-engine-off');await expect(off).toBeVisible();await expect(page.locator('.su-engine-off-heading')).toBeHidden();
 const heading=off.getByText('Engine is off',{exact:true});expect(await heading.evaluate(el=>({weight:getComputedStyle(el).fontWeight,size:getComputedStyle(el).fontSize}))).toEqual({weight:'500',size:'18px'});
 const enable=off.getByRole('button',{name:'Enable Engine',exact:true});expect(await enable.evaluate(el=>({weight:getComputedStyle(el).fontWeight,height:el.getBoundingClientRect().height}))).toEqual({weight:'400',height:44});
 for(const counter of await engines.locator('.su-engine-tab-count').all()){await expect(counter).toHaveCSS('font-weight','400');await expect(counter).toHaveCSS('font-size','12px');}
 const shell=page.locator(layout==='classic'?'.sterling-workspace-shell':'.stellar-app');expect(await shell.evaluate(el=>el.scrollWidth-el.clientWidth)).toBeLessThanOrEqual(1);
 const reference=process.env.ARC_DESIGN_ATLAS?await page.context().newPage():undefined;const id='signal-off-'+layout;await mkdir(root,{recursive:true});let comparison;
 if(reference){comparison=await compareDesignView(page,{referenceURL:pathToFileURL(resolve(process.env.ARC_DESIGN_ATLAS!,'prototype.html')).href+`?screen=supertrend&theme=${tone}`,width,height,dest:`${root}/pairs/${id}-${tone}-${width}`,referencePage:reference});for(const key of ['fontSize','fontWeight','x'] as const)expect(comparison.actual[key]).toBe(comparison.design[key]);}
 await page.screenshot({path:`${root}/${id}-${tone}-${width}.png`,animations:'disabled'});expect(writes).toBe(0);expect(errors).toEqual([]);await writeFile(`${root}/report-${layout}-${tone}-${width}.json`,JSON.stringify({reports:[{id,designId:'supertrend',width,tone,comparison}],errors},null,2));await reference?.close();
});
