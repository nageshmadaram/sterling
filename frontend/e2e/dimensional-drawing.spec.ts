import {expect,test,type Page} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import {readFileSync} from 'node:fs';
import {mockGuidelinesApp,type GuidelineTheme} from './fixtures/guidelinesApp';

async function openDrawings(page:Page,theme:GuidelineTheme='light',enhanced=false){
  await mockGuidelinesApp(page,theme,false,false,enhanced);
  page.on('dialog',dialog=>dialog.accept());
  await page.goto('/kite');
  await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
  if((page.viewportSize()?.width||1440)<900){
    await page.getByRole('button',{name:'Menu',exact:true}).click();
    await page.getByRole('navigation',{name:'Workspace pages'}).getByRole('button',{name:'Settings',exact:true}).click();
  }else{
    await page.getByRole('button',{name:'Tools ▾',exact:true}).click();
    await page.getByRole('menuitem',{name:'Settings',exact:true}).click();
  }
  const section=page.getByRole('combobox',{name:'Settings section',exact:true});
  await section.waitFor({state:'attached'});
  if(await section.isVisible())await section.selectOption('experience');
  else await page.getByRole('button',{name:'Experience',exact:true}).click();
  const trigger=page.getByRole('button',{name:'Open dimensional drawings',exact:true});
  await expect(trigger).toBeVisible({timeout:15000});await trigger.click();
  const dialog=page.getByRole('dialog',{name:'Dimensional drawings',exact:true});
  await expect(dialog).toBeVisible();
  await expect(page.locator('.workspace-shell')).toHaveAttribute('inert','');
  await expect(dialog.getByRole('img',{name:'Workspace card dimensional drawing'})).toBeVisible();
  return {dialog,trigger};
}
const drawingCases: {theme:GuidelineTheme;enhanced:boolean}[] = [
 ...(['light','dark','europe','magic','magic-dark','hallmark-almanac'] as GuidelineTheme[]).map(theme=>({theme,enhanced:false})),
 {theme:'magic-dark',enhanced:true},
];
for(const {theme,enhanced} of drawingCases){
 test(`${theme}${enhanced?' (enhanced interface)':''}: measured sheet, export and deterministic animation without changing theme`,async({page,context},info)=>{
  const {dialog,trigger}=await openDrawings(page,theme,enhanced);
  const before=await page.evaluate(()=>localStorage.getItem('sterling_appearance_v1'));
  const download=page.waitForEvent('download');await dialog.getByRole('button',{name:'Export measurements',exact:true}).click();
  const file=await download;const values=JSON.parse(readFileSync((await file.path())!,'utf8'));
  const actual=await page.locator('.dd-specimen .chooser-option').first().evaluate(el=>({width:parseFloat(getComputedStyle(el).width),padding:parseFloat(getComputedStyle(el).paddingTop)}));
  expect(values.values.W).toBe(actual.width);expect(values.values.S1).toBe(actual.padding);expect(values.values.V1).toBeNull();
  expect(values.source).toContain('WorkspaceChooser.tsx');
  await dialog.getByRole('combobox',{name:'Component',exact:true}).selectOption('setting');
  await expect(dialog.getByRole('img',{name:'Settings control dimensional drawing'})).toBeVisible();
  await dialog.getByRole('combobox',{name:'Component',exact:true}).selectOption('theme');
  await expect(dialog.getByRole('img',{name:'Theme preview card dimensional drawing'})).toBeVisible();
  await dialog.getByRole('combobox',{name:'Component',exact:true}).selectOption('card');
  await expect(dialog.getByRole('img',{name:'Workspace card dimensional drawing'})).toBeVisible();
  const exportWait=page.waitForEvent('download');await dialog.getByRole('button',{name:'Export HTML + motion'}).click();
  const htmlFile=await exportWait;const output=info.outputPath('component-sheet.html');await htmlFile.saveAs(output);
  const html=readFileSync(output,'utf8');expect(html).not.toContain('PRIVATE CONTENT');
  const exported=await context.newPage();await exported.route('**/*',r=>r.abort());await exported.setContent(html);
  const check=await exported.evaluate(()=>{
    const render=(window as Window&{renderDimensionalDrawing:(t:number)=>void}).renderDimensionalDrawing;
    render(1.2);const first=document.querySelector('[data-dd-camera]')!.getAttribute('transform');
    render(7);const exploded=document.querySelector('[data-dd-camera]')!.getAttribute('transform');
    render(1.2);const again=document.querySelector('[data-dd-camera]')!.getAttribute('transform');return{first,exploded,again};
  });
  expect(check.first).toBe(check.again);expect(check.first).not.toBe(check.exploded);await exported.close();
  const audit=await new AxeBuilder({page}).include('.dd-overlay').withTags(['wcag2a','wcag2aa','wcag21aa']).analyze();
  expect(audit.violations.map(v=>({id:v.id,targets:v.nodes.map(n=>n.target)}))).toEqual([]);
  await page.screenshot({path:info.outputPath('drawing-viewer.png'),fullPage:true});
  expect(await page.evaluate(()=>localStorage.getItem('sterling_appearance_v1'))).toBe(before);
  await page.keyboard.press('Escape');await expect(dialog).not.toBeVisible();await expect(trigger).toBeFocused();
 });
}
test('selector validation, manual frame seeking and reduced-motion behavior',async({page})=>{
  await page.emulateMedia({reducedMotion:'reduce'});
  const {dialog}=await openDrawings(page);
  await expect(dialog.getByRole('button',{name:'Play 11 s animation'})).toBeDisabled();
  await dialog.getByRole('combobox',{name:'Component',exact:true}).selectOption('selector');
  await dialog.getByLabel('CSS selector',{exact:true}).fill('button[');
  await dialog.getByRole('button',{name:'Measure selector'}).click();await expect(dialog.getByRole('alert')).toBeVisible();
  await dialog.getByLabel('CSS selector',{exact:true}).fill('.appearance-heading');
  await dialog.getByRole('button',{name:'Measure selector'}).click();
  await expect(dialog.getByRole('img',{name:'Selected component dimensional drawing'})).toBeVisible();
  await dialog.getByLabel('Animation time',{exact:true}).fill('4.5');
  await expect(dialog.getByLabel('Current animation time')).toContainText('4.5');
});
