import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {expect,test} from '@playwright/test';

/** Geometry regression: first-child wordmark text is NOT a 26px logo wrapper.
 * Check text ink (Range), not only the element box: overflowing inline text
 * can visually collide while getBoundingClientRect() still reports 26px.
 */
const cssFiles=[
  'src/styles/globals.css',
  'src/styles/workspace.css',
  'src/styles/mobileSurfaceFixes.css',
];
const styles=cssFiles.map(file=>readFileSync(resolve(process.cwd(),file),'utf8'));

for(const width of [320,360,390,412,768]){
  for(const label of ['Arc','Echo','Space']){
    test(`Classic mobile ${label} wordmark and label do not overlap at ${width}px`,async({page})=>{
      await page.setViewportSize({width,height:844});
      await page.setContent(`<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"></head>
        <body data-mobile-style="app">
        <div class="workspace-shell is-kite"><div class="term-root">
          <div class="sterling-header-row" style="display:flex;align-items:center;gap:16px;height:56px;min-height:56px;box-sizing:border-box;padding:0 16px">
            <button class="sterling-classic-nav-trigger" type="button" aria-label="Open navigation">☷</button>
            <button class="sterling-home-button workspace-wordmark" type="button" aria-label="SterlingHQ choose workspace"><span class="sterling-brand-text">SterlingHQ</span></button>
            <span class="workspace-current workspace-active-name" aria-current="page">${label}</span>
            <div style="flex:1;min-width:0"></div>
            <div class="sterling-mobile-header-actions"><button type="button" style="width:32px;height:32px">⌕</button><button type="button" style="width:32px;height:32px">●</button></div>
          </div>
        </div></div></body></html>`);
      for(const css of styles)await page.addStyleTag({content:css});
      const geometry=await page.evaluate(()=>{
        const brand=document.querySelector<HTMLElement>('.sterling-header-row .sterling-brand-text')!;
        const label=document.querySelector<HTMLElement>('.sterling-header-row .workspace-active-name')!;
        const header=document.querySelector<HTMLElement>('.sterling-header-row')!;
        const range=document.createRange();
        range.selectNodeContents(brand);
        const ink=range.getBoundingClientRect();
        const box=brand.getBoundingClientRect();
        const labelBox=label.getBoundingClientRect();
        return {
          brandWidth:box.width,
          inkWidth:ink.width,
          inkRight:ink.right,
          labelLeft:labelBox.left,
          labelRight:labelBox.right,
          headerRight:header.getBoundingClientRect().right,
          hasVisibleBrand:getComputedStyle(brand).display!=='none',
        };
      });
      expect(geometry.hasVisibleBrand).toBe(true);
      expect(geometry.brandWidth).toBeGreaterThanOrEqual(geometry.inkWidth-1);
      expect(geometry.labelLeft-geometry.inkRight).toBeGreaterThanOrEqual(3);
      expect(geometry.labelRight).toBeLessThanOrEqual(geometry.headerRight+1);
    });
  }
}
