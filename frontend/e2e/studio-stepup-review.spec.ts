import {test,expect} from '@playwright/test';
import {openStudio,nav} from './fixtures/arcNativeReview';
import {compareDesignView} from './studio-reference/compare.mjs';
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
for(const layout of ['classic','new'] as const)for(const width of [390,1440])test(`StepUp presentation ${layout} ${width}`,async({page})=>{
 await page.setViewportSize({width,height:900});await openStudio(page,'light','ready',layout);await nav(page,'dashboard');await page.evaluate(()=>dispatchEvent(new CustomEvent('stellar-workbench-view',{detail:'signals'})));await page.getByRole('tab',{name:/Open StepUp signals strategy/}).click();const select=page.getByRole('combobox',{name:'StepUp version',exact:true});
 for(const version of ['classic','next']){if(await select.isVisible()){await select.selectOption(version);await expect(select).toHaveValue(version);}else{const tab=page.getByRole('tab',{name:version==='next'?/StepUp Next/:/^StepUp PHP$/});await tab.click();await expect(tab).toHaveAttribute('aria-selected','true');}const design=version==='next'?'stepup-next':'stepup-php';await compareDesignView(page,{referenceURL:pathToFileURL(resolve(process.env.ARC_DESIGN_ATLAS!,'prototype.html')).href+`?screen=${design}`,width,height:900,dest:`test-results/arc-stepup-review/${layout}-${width}/${design}`});}
});
