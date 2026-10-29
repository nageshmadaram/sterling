import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {expect,it} from 'vitest';

// This is an integration-source guard, not proof of visual quality or media playback.
const source=resolve(process.cwd(),'..');
const read=(path:string)=>readFileSync(resolve(source,path),'utf8');

it('loads the same reference player presentation in hosted TV and Radio',()=>{
 const css=read('frontend/public/media/color-scheme.css');
 const tv=read('backend/app/media_templates/tv.html');
 const radio=read('backend/app/media_templates/radio.html');
 for(const html of [tv,radio]){
  expect(html).toContain('<link rel="stylesheet" href="/media/color-scheme.css">');
  expect(html).not.toContain('id="btn-space"');
  expect(html).not.toContain('id="btn-echo"');
 }
 expect(css).toContain('Reference-guided Sterling player composition');
 expect(css).toContain('html body.theme-spotify.tm-now-open #video-surface-card');
 expect(css).toContain('html body #mobile-player-sheet .radio-mobile-art');
 expect(css).toContain('(max-width:767px) and (orientation:portrait)');
 expect(css).toContain('(max-width:1024px) and (orientation:landscape)');
 expect(css).toContain('prefers-reduced-motion:reduce');
});

it('retains the original live-player controls instead of replacing the engines',()=>{
 const tv=read('frontend/tv-mobile/mobile.js');
 const radio=read('backend/app/media_templates/radio.html');
 expect(tv).toContain("now.id='tv-now-playing'");
 expect(tv).toContain("action('play','Play or pause live TV'");
 expect(tv).toContain("action('pip','Picture in picture'");
 expect(radio).toContain('id="mobile-player-sheet"');
 expect(radio).toContain('data-radio-click="56"');
 expect(radio).toContain('data-radio-click="55"');
 expect(radio).toContain('data-radio-click="57"');
});
