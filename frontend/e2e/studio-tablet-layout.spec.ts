import {test,expect} from '@playwright/test';
import {mkdir,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {openStudio,nav} from './fixtures/arcNativeReview';
import {compareDesignView} from './studio-reference/compare.mjs';
for(const layout of ['new','classic'] as const)for(const tone of ['light','dark'])test(`ARC tablet layout ${layout} ${tone}`,async({page})=>{
 const root='test-results/arc-tablet-layout',width=768,height=1024;await page.setViewportSize({width,height});await openStudio(page,tone,'ready',layout);let businessWrites=0;const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(!['GET','HEAD','OPTIONS'].includes(r.method())&&r.url().includes('/api/')&&new URL(r.url()).pathname!=='/api/v1/auth/preferences')businessWrites++;});
 const reference=await page.context().newPage(),reports:unknown[]=[];await mkdir(root,{recursive:true});
 for(const [route,design,heading] of [['dashboard','overview','Overview'],['orders','orders','Orders'],['positions','positions','Positions'],['holdings','holdings','Holdings'],['data','data','Data'],['todo','todo','To-do']] as const){
  await nav(page,route);await expect(page.locator('h1:visible').first()).toHaveText(heading);if(route==='dashboard'){const captions=page.locator('.hero small');await expect(captions).toHaveCount(3);for(const caption of await captions.all())await expect(caption).toHaveCSS('color',tone==='dark'?'rgb(194, 204, 195)':'rgb(82, 96, 82)');}await page.waitForTimeout(180);await page.locator('.stellar-app').evaluate(el=>el.scrollTop=0);
  const id=`tablet-${design}-${layout}`,comparison=await compareDesignView(page,{referenceURL:pathToFileURL(resolve(process.env.ARC_DESIGN_ATLAS!,'prototype.html')).href+`?screen=${design}&theme=${tone}`,width,height,dest:`${root}/pairs/${id}-${tone}-${width}`,referencePage:reference});for(const key of ['x','fontWeight','fontSize'] as const)expect(comparison.actual[key],`${route} ${key}`).toBe(comparison.design[key]);expect(comparison.actual.documentOverflow).toBeLessThanOrEqual(1);reports.push({id,designId:design,width,height,tone,comparison});
 }
 await nav(page,'dashboard');await expect(page.locator('h1:visible').first()).toHaveText('Overview');const boundaries=[];
 for(const [size,x] of [[700,20],[701,188],[1050,188],[1051,240]]){await page.setViewportSize({width:size,height});await expect(page.locator('h1:visible').first()).toHaveCSS('font-size',size<=700?'27px':'32px');const box=await page.locator('h1:visible').first().boundingBox();expect(box!.x,`width ${size}`).toBe(x);expect(await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(1);boundaries.push({width:size,x:box!.x});}
 expect(businessWrites).toBe(0);expect(errors).toEqual([]);await writeFile(`${root}/report-${layout}-${tone}-${width}.json`,JSON.stringify({reports,boundaries,businessWrites,errors},null,2));await reference.close();
});
