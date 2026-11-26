import {expect,test} from '@playwright/test';
import {readFileSync} from 'node:fs';
import path from 'node:path';

// This test is intentionally independent of dist, APIs and application startup.
// The full application regression remains in desktop-classic-drawer.spec.ts.
const full=readFileSync(path.resolve(import.meta.dirname,'../src/components/kite/ClassicMobileNavigation.css'),'utf8');
const marker='/* Desktop-only Arc drawer parity.';
const split=full.indexOf(marker);
if(split<0)throw new Error('Missing desktop-only drawer stylesheet boundary');
const baseline=full.slice(0,split);
const hasPinEditor=baseline.includes('.sterling-classic-nav-pin-edit');
const prefix='sterling-classic-nav-';
const drawer='#sterling-classic-mobile-navigation';
const footer=drawer+' footer';
const main=drawer+' nav';
const trading=drawer+' [data-group="trading"]';
const search=drawer+' .'+prefix+'search';
const picker=drawer+' .'+prefix+'pin-picker';
const markup=('<div class="@backdrop" data-state="open"><aside id="sterling-classic-mobile-navigation" class="@drawer" role="dialog" data-compact-height="false" data-search-focused="false"><header class="@header"><span class="@brand"><span class="@mark">&gt;_</span><strong>SterlingHQ</strong></span><div class="@header-actions"><button class="@search-toggle">Search</button><button class="@close">Close</button></div></header><div class="@search" hidden><input type="search"></div><nav class="@main"><section class="@section" data-group="pinned" data-divider="true" data-expanded="true"><div class="@section-head"><button class="@section-toggle">Pinned</button><button class="@pin-edit">Edit</button><button class="@expand-icon">Expand</button></div><div class="@collapse"><div class="@section-items"><div class="@item" data-current="true"><button class="@link" aria-current="page"><span class="@indicator"></span><span class="@icon">P</span><span class="@label">PCR</span></button></div></div></div></section><section class="@section" data-group="trading" data-expanded="false"><div class="@section-head"><button class="@section-toggle">Trading</button></div><div class="@collapse"><div class="@section-items">'+Array.from({length:25},(_,i)=>'<div class="@item"><button class="@link"><span class="@icon">O</span><span class="@label">Order '+i+'</span></button></div>').join('')+'</div></div></section><div class="@pin-picker" hidden><div class="@pin-picker-heading"><strong>Manage pinned</strong><button>Done</button></div><button class="@pin-choice" aria-pressed="true">PCR<span class="@pin-choice-state">Pinned</span></button></div></nav><footer class="@footer"><div class="@footer-primary"><button>Settings</button><button>Help</button></div><div class="@footer-utilities"><button>Customize</button></div></footer></aside></div><aside id="legacy" class="@drawer sterling-legacy-nav-drawer"><header class="@header"><span class="@brand"><span class="@mark">Legacy</span></span></header></aside>').replaceAll('@',prefix);
const fallback='body{margin:0;font-family:Arial,sans-serif}[hidden]{display:none!important}.'+prefix+'drawer{display:flex;flex-direction:column;overflow-y:auto;padding:12px;scrollbar-gutter:stable}.'+prefix+'header button{min-width:44px;min-height:44px}';

for(const [width,height] of [[320,600],[390,844],[768,900],[900,520]]){
 for(const theme of ['light','dark']){
  test(`CSS isolation mobile ${width}x${height} ${theme}`,async({page})=>{
   await page.setViewportSize({width,height});
   await page.emulateMedia({reducedMotion:'reduce'});
   const load=async(css:string)=>page.setContent('<!doctype html><html data-theme="'+theme+'"><head><meta name="viewport" content="width=device-width,initial-scale=1"><style>'+fallback+'\n'+css+'</style></head><body>'+markup+'</body></html>');
   const snapshot=async()=>page.evaluate(()=>Array.from(document.querySelectorAll('#sterling-classic-mobile-navigation,#sterling-classic-mobile-navigation *,#legacy,#legacy *')).map(el=>{
    const style=getComputedStyle(el);
    return [el.className,...Array.from(style).map(key=>style.getPropertyValue(key)),el.getBoundingClientRect().toJSON()];
   }));
   await load(baseline);const before=await snapshot();
   await load(full);expect(await snapshot()).toEqual(before);
  });
 }
}
for(const [width,height] of [[901,960],[1280,720],[1600,900],[1920,1080]]){
 for(const theme of ['light','dark']){
  test(`CSS isolation desktop ${width}x${height} ${theme}`,async({page})=>{
   await page.setViewportSize({width,height});
   await page.emulateMedia({reducedMotion:'reduce'});
   await page.setContent('<!doctype html><html data-theme="'+theme+'"><head><meta name="viewport" content="width=device-width,initial-scale=1"><style>'+fallback+'\n'+full+'</style></head><body>'+markup+'</body></html>');
   const q=(s:string)=>page.locator(s).first();
   const geom=async(h:number)=>{
    const d=(await q(drawer).boundingBox())!,f=(await q(footer).boundingBox())!;
    expect(Math.abs(d.height-h)).toBeLessThan(2);
    expect(Math.abs(f.y+f.height-h)).toBeLessThan(2);
   };
   await geom(height);
   expect(await q(drawer).evaluate(el=>getComputedStyle(el).getPropertyValue('--drawer-bg').trim())).toBe(theme==='dark'?'#0f172a':'#fff');
   await expect(q(drawer)).toHaveCSS('overflow-y','hidden');
   await expect(q(main)).toHaveCSS('overflow-y','auto');
   await expect(q(drawer+' .'+prefix+'mark')).toHaveCSS('display','grid');
   await expect(q(drawer+' .'+prefix+'link')).toHaveCSS('display','flex');
   await expect(q(drawer+' .'+prefix+'link')).toHaveCSS('border-top-width','0px');
   await expect(q(drawer+' .'+prefix+'footer-primary')).toHaveCSS('display','grid');
   expect(await q('#legacy').evaluate(el=>getComputedStyle(el).getPropertyValue('--drawer-bg').trim())).toBe('');
   await expect(q(trading+' .'+prefix+'collapse')).toHaveCSS('display','none');
   await q(trading).evaluate(el=>el.setAttribute('data-expanded','true'));
   await expect(q(trading+' .'+prefix+'collapse')).toHaveCSS('display','grid');
   await q(main).evaluate(el=>el.scrollTop=el.scrollHeight);
   expect(await q(main).evaluate(el=>el.scrollTop)).toBeGreaterThan(0);
   await geom(height);
   await q(trading).evaluate(el=>el.setAttribute('data-expanded','false'));
   await q(search).evaluate(el=>el.removeAttribute('hidden'));
   await q(drawer).evaluate(el=>el.setAttribute('data-search-focused','true'));
   await expect(q(search)).toHaveCSS('display','flex');
   await expect(q(search+' input')).toHaveCSS('border-top-width','0px');
   await expect(q(drawer+' .'+prefix+'footer-utilities')).toHaveCSS('display','flex');
   await geom(height);
   await q(search).evaluate(el=>el.setAttribute('hidden',''));
   if(hasPinEditor){
    await q(picker).evaluate(el=>el.removeAttribute('hidden'));
    await expect(q(picker+' .'+prefix+'pin-choice')).toHaveCSS('display','flex');
    await expect(q(picker+' .'+prefix+'pin-choice')).toHaveCSS('border-top-width','0px');
    await geom(height);
   }
   await page.setViewportSize({width,height:650});
   await geom(650);
  });
 }
}
