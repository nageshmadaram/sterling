import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {expect,it} from 'vitest';

const root=resolve(process.cwd(),'..');
const read=(path:string)=>readFileSync(resolve(root,path),'utf8');
const marker='/* Geometry-only reference alignment (TV + Radio, 2026-10-29).';

it('keeps the original minimize/options buttons in both live-player headers',()=>{
 const radio=read('backend/app/media_templates/radio.html');
 const tvMobile=read('frontend/tv-mobile/mobile.js');
 const style=read('frontend/media/experience.css');
 expect(radio).toContain('data-radio-click="70"');
 expect(radio).toContain('aria-label="Close Now Playing"');
 expect(radio).toContain('data-radio-click="82"');
 expect(radio).toContain('aria-label="Radio options"');
 expect(tvMobile).toContain("action('collapse','Close Now Playing','down')");
 expect(tvMobile).toContain("action('more','Now Playing options','more')");
 expect(style).toContain(marker);
 expect(style).toContain('grid-template-columns:44px minmax(0,1fr) 44px');
});

it('changes only player geometry: no theme, icon, background or outer-header mutations',()=>{
 const style=read('frontend/media/experience.css');
 const patch=style.slice(style.indexOf(marker));
 expect(patch).toContain('#tv-now-playing .tm-now-head');
 expect(patch).toContain('#mobile-player-sheet .radio-np-head');
 expect(patch).toContain('aspect-ratio:1');
 expect(patch).toContain('width:64px!important');
 // Only layout metrics and alignment are valid in the new CSS section.
 const changedProperties=[...patch.matchAll(/(?:^|[;{])\s*([a-z-]+)\s*:/gm)].map(match=>match[1]);
 const geometryOnly=new Set([
  'align-items','aspect-ratio','column-gap','display','flex','font-size',
  'grid-column','grid-row','grid-template-columns','height','justify-content',
  'justify-self','left','line-height','margin','margin-bottom','margin-top','max-width',
  'min-height','min-width','overflow','padding','padding-top','right','text-align',
  'text-overflow','width'
 ]);
 expect(changedProperties.length).toBeGreaterThan(25);
 expect(changedProperties.filter(property=>!geometryOnly.has(property))).toEqual([]);
 expect(patch).not.toMatch(/display\s*:\s*none/);
 // No duplicated top-level header navigation from the supplied prototype.
 expect(patch).not.toContain('#global-header');
 expect(patch).not.toContain('#tv-mobile-shell');
 expect(patch).not.toContain('#spotify-app');
});

it('preserves Black/Auto TV backdrop selection and original playback handlers',()=>{
 const tv=read('backend/app/media_templates/tv.html');
 const tvMobile=read('frontend/tv-mobile/mobile.js');
 const radio=read('backend/app/media_templates/radio.html');
 const tvTheme=read('frontend/public/tv/appearance.css');
 const colorScheme=read('frontend/public/media/color-scheme.css');
 expect(tv).toContain('body[data-tv-backdrop="black"] #tv-now-playing');
 expect(tv).toContain('body[data-tv-backdrop="auto"] #tv-now-playing');
 expect(tvTheme).toContain('[data-tv-backdrop="auto"] #tv-now-playing');
 expect(colorScheme).not.toContain('Reference-guided Sterling player composition');
 expect(tvMobile).toContain("action('play','Play or pause live TV'");
 expect(tvMobile).toContain("action('pip','Picture in picture'");
 expect(radio).toContain('data-radio-click="56"');
 expect(radio).toContain('data-radio-click="55"');
 expect(radio).toContain('data-radio-click="57"');
});
