import {test, expect} from '@playwright/test';
import {hallmarkSession} from './fixtures/hallmark-session';
import {HALLMARK_THEMES} from '../src/appearance/catalog';

// Presentation acceptance uses synthetic API fixtures, never a broker session.
for (const workspace of ['/','/kite','/administration','/tv','/radio']) for (const width of [1440, 390]) {
  test(`all Hallmark materials can be selected and restored in ${workspace} at ${width}px`, async ({page}, info) => {
    test.setTimeout(120_000);
    await page.setViewportSize({width, height:900});
    await hallmarkSession(page,workspace==='/administration');
    await page.goto(workspace);
    const evidence:unknown[]=[];
    for (const theme of HALLMARK_THEMES) {
      const kite=workspace==='/kite'&&width===1440;
      await page.getByRole('button',{name:kite?'Choose theme':'Menu',exact:true}).click();
      const tree = page.locator(kite?'.sterling-theme-menu .hallmark-tree':'.account-menu .hallmark-tree');
      const root = tree.locator(':scope > summary');
      if (!(await tree.evaluate(node => (node as HTMLDetailsElement).open))) await root.click();
      const mode = tree.locator(':scope > .hallmark-submenu > details').filter({has:page.locator(':scope > summary', {hasText:theme.dark?'Dark':'Light'})});
      if (!(await mode.evaluate(node => (node as HTMLDetailsElement).open))) await mode.locator(':scope > summary').click();
      await expect(tree.locator(':scope > .hallmark-submenu > details')).toHaveCount(2);
      await expect(mode.locator('details')).toHaveCount(0);
      if(!kite) {
        const list=mode.locator(':scope > .hallmark-theme-list');
        const size=await list.evaluate(node=>({height:node.getBoundingClientRect().height,content:node.scrollHeight}));
        expect(size.height).toBeLessThan((page.viewportSize()?.height||900)/2);
        expect(size.content).toBeGreaterThan(size.height);
      }
      if(kite&&width===1440) {
        const bounds=await tree.locator('details[open] > .hallmark-submenu').evaluateAll(nodes=>nodes.filter(node=>{
          for(let parent=node.parentElement;parent;parent=parent.parentElement)if(parent instanceof HTMLDetailsElement&&!parent.open)return false;
          return true;
        }).map(node=>{
          const r=node.getBoundingClientRect();return {left:r.left,top:r.top,right:r.right,bottom:r.bottom};
        }));
        for(const boundsOfPanel of bounds) {
          expect(boundsOfPanel.left).toBeGreaterThanOrEqual(0);
          expect(boundsOfPanel.top).toBeGreaterThanOrEqual(0);
          expect(boundsOfPanel.right).toBeLessThanOrEqual(width);
          expect(boundsOfPanel.bottom).toBeLessThanOrEqual(900);
        }
      }
      await mode.getByRole('menuitemradio',{name:theme.name,exact:true}).click();
      await expect(page.locator('html')).toHaveAttribute('data-appearance',theme.id);
      expect(await page.locator('html').evaluate(node=>node.style.getPropertyValue('--st-ui-surface'))).toBe(theme.surface);
      expect(await page.locator('html').evaluate(node=>node.style.getPropertyValue('--k-red'))).toBe('');
      if(workspace==='/tv'||workspace==='/radio') {
        await expect(page.frameLocator(`iframe[title="Sterling ${workspace==='/tv'?'TV':'Radio'} player"]`).locator('html')).toHaveAttribute('data-material',theme.id);
        expect(await page.frameLocator(`iframe[title="Sterling ${workspace==='/tv'?'TV':'Radio'} player"]`).locator('html').evaluate(node=>node.style.getPropertyValue('--hallmark-bg'))).toBe(theme.bg);
      }
      await expect(page.locator('.workspace-shell')).toBeVisible();
      evidence.push({theme:theme.id,workspace,width,styles:await page.locator('.workspace-shell').evaluate(node=>{
        const s=getComputedStyle(node);return {background:s.backgroundColor,color:s.color,font:s.fontFamily};
      })});
      if(theme===HALLMARK_THEMES[0]||theme===HALLMARK_THEMES.at(-1)) {
        await info.attach(theme.id,{body:await page.screenshot(),contentType:'image/png'});
      }
    }
    await info.attach('theme-matrix',{body:JSON.stringify(evidence,null,2),contentType:'application/json'});
    await page.reload();
    await expect(page.locator('html')).toHaveAttribute('data-appearance',HALLMARK_THEMES.at(-1)!.id);
    const kite=workspace==='/kite'&&width===1440;
    await page.getByRole('button',{name:kite?'Choose theme':'Menu',exact:true}).click();
    if(kite)await page.getByRole('menuitemradio',{name:'☀ Light',exact:true}).click();
    else await page.getByRole('button',{name:'☀ Light',exact:true}).click();
    await expect(page.locator('html')).toHaveAttribute('data-appearance','default');
    if(workspace==='/tv'||workspace==='/radio')await expect(page.frameLocator(`iframe[title="Sterling ${workspace==='/tv'?'TV':'Radio'} player"]`).locator('html')).not.toHaveAttribute('data-material',/^hallmark-/);
  });
}
