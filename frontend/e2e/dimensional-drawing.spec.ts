import {expect,test,type Page} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import {readFileSync} from 'node:fs';
import {mockGuidelinesApp,type GuidelineTheme} from './fixtures/guidelinesApp';

async function openDrawings(page:Page,theme:GuidelineTheme='light',enhanced=false){
  await mockGuidelinesApp(page,theme,false,false,enhanced);
  page.on('dialog',dialog=>dialog.accept());
  await page.goto('/kite');
  await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
  // Account menu may be offered by two responsive layouts, but only one may
  // be mounted. A CSS-only hide leaves a second photo/control in the DOM.
  await expect(page.locator('.account-menu-trigger')).toHaveCount(1);
  const trigger=(page.viewportSize()?.width||1440)<900
    ?page.locator('.sterling-mobile-controls .account-menu-trigger')
    :page.locator('.kite-desktop-account-menu .account-menu-trigger');
  await expect(trigger).toBeVisible({timeout:15000});
  await trigger.click();
  const launch=page.getByRole('button',{name:'Open dimensional drawings',exact:true});
  await expect(launch).toBeVisible({timeout:15000});await launch.click();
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
  test.skip(info.project.name==='mobile-chromium','Drawing tool is desktop-only');
  const {dialog,trigger}=await openDrawings(page,theme,enhanced);
  await expect(page.getByRole('button',{name:'Open dimensional drawings',exact:true})).toHaveCount(0);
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

test('exactly one account avatar survives desktop-to-phone transitions',async({page})=>{
  await mockGuidelinesApp(page,'light',false,false,false);
  await page.setViewportSize({width:1280,height:800});
  await page.goto('/kite');
  await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
  await expect(page.locator('.kite-desktop-account-menu .account-menu-trigger')).toHaveCount(1);
  await expect(page.locator('.account-menu-trigger')).toHaveCount(1);
  await page.setViewportSize({width:390,height:844});
  await expect(page.locator('.sterling-mobile-controls .account-menu-trigger')).toHaveCount(1);
  await expect(page.locator('.kite-desktop-account-menu')).toHaveCount(0);
  await expect(page.locator('.account-menu-trigger')).toHaveCount(1);
  await page.setViewportSize({width:1280,height:800});
  await expect(page.locator('.kite-desktop-account-menu .account-menu-trigger')).toHaveCount(1);
  await expect(page.locator('.sterling-mobile-controls')).toHaveCount(0);
  await expect(page.locator('.account-menu-trigger')).toHaveCount(1);
});

test('selector validation, manual frame seeking and reduced-motion behavior',async({page},info)=>{
  test.skip(info.project.name==='mobile-chromium','Drawing tool is desktop-only');
  await page.emulateMedia({reducedMotion:'reduce'});
  const {dialog}=await openDrawings(page);
  await expect(dialog.getByRole('button',{name:'Play 11 s animation'})).toBeDisabled();
  await dialog.getByRole('combobox',{name:'Component',exact:true}).selectOption('selector');
  await dialog.getByLabel('CSS selector',{exact:true}).fill('button[');
  await dialog.getByRole('button',{name:'Measure selector'}).click();await expect(dialog.getByRole('alert')).toBeVisible();
  await dialog.getByLabel('CSS selector',{exact:true}).fill('.account-menu-trigger');
  await dialog.getByRole('button',{name:'Measure selector'}).click();
  await expect(dialog.getByRole('img',{name:'Selected component dimensional drawing'})).toBeVisible();
  await dialog.getByLabel('Animation time',{exact:true}).fill('4.5');
  await expect(dialog.getByLabel('Current animation time')).toContainText('4.5');
});


test('profile avatar remains an actual circle at desktop and mobile widths in KITE, Echo and Space',async({page})=>{
  await mockGuidelinesApp(page,'light',false,false,false);
  // Real account-photo markup, not only the initials fallback.
  await page.route('**/api/v1/auth/profile',route=>route.fulfill({json:{
    username:'operator',display_name:'Operator',role:'user',user_id:'operator',
    photo:'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScL7nAAAAABJRU5ErkJggg==',
  }}));
  for(const pathname of ['/kite','/radio','/tv']){
    for(const width of [1280,390]){
      await page.setViewportSize({width,height:844});
      await page.goto(pathname);
      await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
      const avatar=page.locator('.account-menu-trigger');
      await expect(avatar).toHaveCount(1);
      await expect(avatar).toBeVisible();
      const dimensions=await avatar.evaluate(element=>{
        const outer=element.getBoundingClientRect();
        const image=element.querySelector('img.account-profile-photo');
        const inner=image?.getBoundingClientRect();
        return {outerWidth:outer.width,outerHeight:outer.height,
          innerWidth:inner?.width,innerHeight:inner?.height,
          radius:getComputedStyle(element).borderRadius};
      });
      expect(dimensions.outerWidth,pathname+' at '+width).toBe(44);
      expect(dimensions.outerHeight,pathname+' at '+width).toBe(44);
      // The outer button may have a 1px transparent border.
      expect(dimensions.innerWidth,pathname+' image at '+width).toBe(dimensions.innerHeight);
      expect(dimensions.innerWidth).toBeGreaterThanOrEqual(40);
      expect(dimensions.radius).toBe('50%');
    }
  }
});

test('drawing launchers are desktop-only and an open viewer closes on mobile transition',async({page},info)=>{
  await mockGuidelinesApp(page,'light',false,false,false);
  await page.setViewportSize({width:1280,height:800});
  await page.goto('/kite');
  await expect(page.locator('html')).toHaveAttribute('data-startup','ready',{timeout:30000});
  const desktop=info.project.name==='desktop-chromium';
  await page.locator('.account-menu-trigger').click();
  await expect(page.getByRole('button',{name:'Open dimensional drawings',exact:true})).toHaveCount(desktop?1:0);
  await page.getByRole('button',{name:'Profile & security'}).click();
  await expect(page.getByRole('dialog',{name:'Sterling profile'})).toBeVisible();
  await expect(page.getByRole('button',{name:'Open dimensional drawings',exact:true})).toHaveCount(desktop?1:0);
  if(desktop){
    await page.getByRole('button',{name:'Open dimensional drawings',exact:true}).click();
    await expect(page.getByRole('dialog',{name:'Dimensional drawings',exact:true})).toBeVisible();
    await page.setViewportSize({width:390,height:844});
    await expect(page.getByRole('dialog',{name:'Dimensional drawings',exact:true})).toHaveCount(0);
    await page.setViewportSize({width:1280,height:800});
    // Re-qualifying for desktop must not reopen an already-dismissed viewer.
    await expect(page.getByRole('dialog',{name:'Dimensional drawings',exact:true})).toHaveCount(0);
  }else{
    await page.getByRole('button',{name:'Close profile'}).click();
    await page.setViewportSize({width:390,height:844});
  }
  await page.locator('.account-menu-trigger').click();
  await expect(page.getByRole('button',{name:'Open dimensional drawings',exact:true})).toHaveCount(desktop?1:0);
  if(desktop){
    await page.setViewportSize({width:390,height:844});
    await expect(page.getByRole('button',{name:'Open dimensional drawings',exact:true})).toHaveCount(0);
  }
});
