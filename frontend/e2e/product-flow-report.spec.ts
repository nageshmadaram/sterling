import {expect,test} from '@playwright/test';
import {renderReport} from '../scripts/product-flow-report.mjs';
for(const width of [320,390,1440])for(const colorScheme of ['light','dark'] as const)test(`flow report ${width} ${colorScheme}: long evidence and empty filters`,async({page},info)=>{
 await page.setViewportSize({width,height:900});await page.emulateMedia({colorScheme});
 const sample={suite:'backend',file:'backend/tests/test_report.py',title:'test_'+('very_long_identifier_'.repeat(12)),status:'failed',error:'AssertionError: '+('long_unbroken_failure_details_'.repeat(30))};
 const flow={id:'sample',title:'Report evidence',area:'Operations',status:'failed',counts:{passed:0,failed:1,not_run:0},matched:[sample],missing:[],steps:['Read the failing assertion.'],acceptance:'Synthetic fixture.'};
 await page.setContent(renderReport({context:{sha:'a'.repeat(40)},generatedAt:'2026-11-08T00:00:00Z',current:true,errors:[],flows:[flow]}));
 await expect(page.getByText(sample.title,{exact:false})).toBeVisible();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
 await page.getByRole('button',{name:'Passed',exact:true}).click();await expect(page.getByRole('status')).toHaveText('No flows in this filter.');await expect(page.locator('article')).toBeHidden();
 await page.getByRole('button',{name:'Incomplete / not run',exact:true}).click();await expect(page.getByRole('status')).toHaveText('No incomplete flows in this report.');
 await page.getByRole('button',{name:'Failed',exact:true}).click();await expect(page.locator('article')).toBeVisible();await expect(page.getByRole('status')).toBeHidden();await expect(page.getByRole('button',{name:'Failed',exact:true})).toHaveAttribute('aria-pressed','true');
 await page.screenshot({path:info.outputPath(`report-${width}-${colorScheme}.png`)});
});
