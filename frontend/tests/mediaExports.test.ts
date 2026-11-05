import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {cpSync,mkdtempSync,mkdirSync,readFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,resolve} from 'node:path';
import {expect,it} from 'vitest';

it('regenerates hosted and standalone media artifacts without accumulating changes',()=>{
 const source=resolve(process.cwd(),'..'),root=mkdtempSync(resolve(tmpdir(),'sterling-export-audit-'));
 const paths=['backend/app/media_templates/tv.html','sterling-iptv/sterling-iptv.html','sterling-radio/sterling-radio.html'];
 try {
  // Regeneration must not mutate a parallel developer's working files or a
  // document currently being served by the browser regression harness.
  for(const path of [...paths,'backend/app/media_templates/radio.html','frontend/public/media','frontend/public/tv/appearance.css','frontend/public/radio/appearance.css','frontend/tv-mobile','scripts/export_sterling_tv.py','scripts/embed_tv_mobile.py','scripts/export_sterling_tv.py','scripts/export_sterling_radio.py']){
   mkdirSync(dirname(resolve(root,path)),{recursive:true});cpSync(resolve(source,path),resolve(root,path),{recursive:true});
  }
  const snapshot=()=>paths.map(path=>createHash('sha256').update(readFileSync(resolve(root,path))).digest('hex'));
  const regenerate=()=>{for(const script of ['embed_tv_mobile.py','export_sterling_radio.py'])execFileSync('python3',[resolve(root,'scripts',script)],{cwd:root});};
  const stale='TV/Radio exports are stale: run npm --prefix frontend run media:exports (or bash scripts/install_hooks.sh once so pre-commit does it) and commit them';
  const before=snapshot();regenerate();expect(snapshot(),stale).toEqual(before);
  regenerate();expect(snapshot(),'export regeneration is not deterministic').toEqual(before);
 } finally {rmSync(root,{recursive:true,force:true});}
});


it('keeps universal Surprise synchronized across TV and Radio deployment artifacts',()=>{
 const root=resolve(process.cwd(),'..');
 const read=(path:string)=>readFileSync(resolve(root,path),'utf8');
 const tvAdapter=read('frontend/tv-mobile/mobile.js');
 const tvMarker='surprisePool:()=>allChannels.filter(c=>c.url&&isChannelVisible(c))';
 const radioMarker="surprisePool:()=>MASTER_POOL.filter(s=>s.kind==='radio'";
 const legacyRadioMarker='if(radioExtras){radioExtras.surprise();return;}';
 expect(tvAdapter).toContain(tvMarker);
 for(const path of ['backend/app/media_templates/tv.html','sterling-iptv/sterling-iptv.html']){
  const doc=read(path),start='<!-- TV MOBILE SCRIPT START -->\n<script>\n',end='</script>\n<!-- TV MOBILE SCRIPT END -->';
  const from=doc.indexOf(start),to=doc.indexOf(end,from+start.length);
  expect(from, path+' missing embedded TV adapter').toBeGreaterThanOrEqual(0);
  expect(to, path+' missing TV adapter end marker').toBeGreaterThan(from);
  expect(doc.slice(from+start.length,to), path+' stale embedded TV adapter').toBe(tvAdapter);
  expect(doc).toContain(tvMarker);
 }
 for(const path of ['backend/app/media_templates/radio.html','sterling-radio/sterling-radio.html']){
  const doc=read(path);
  expect(doc, path+' still uses filtered radio Surprise').toContain(radioMarker);
  expect(doc, path+' legacy Shuffle diverged').toContain(legacyRadioMarker);
  expect(doc).not.toContain('pool:()=>(catalogItems.length?catalogItems:MASTER_POOL).map');
 }
 // Exported players embed media/extras.js; stale inline copies silently ignore
 // surprisePool and leave Surprise in both standalone apps nonfunctional.
 const extras=read('frontend/media/extras.js');
 for(const path of ['sterling-iptv/sterling-iptv.html','sterling-radio/sterling-radio.html']){
  const doc=read(path);
  const start=doc.indexOf('/* Sterling media extras, shared by Radio and TV');
  const end=doc.indexOf('\n</script>',start);
  expect(start,path+' missing bundled media Extras').toBeGreaterThanOrEqual(0);
  expect(end,path+' missing media Extras script end').toBeGreaterThan(start);
  expect(doc.slice(start,end),path+' stale bundled Extras').toBe(extras);
  expect(doc).toContain('const universe=a.surprisePool?.()??a.pool?.()??[]');
 }
});

it('embeds the exact shared Surprise implementation in both standalone exports',()=>{
 const root=resolve(process.cwd(),'..');
 const canonical=readFileSync(resolve(root,'frontend/media/extras.js'),'utf8').trim();
 for(const path of ['sterling-iptv/sterling-iptv.html','sterling-radio/sterling-radio.html']){
  const html=readFileSync(resolve(root,path),'utf8');
  const scripts=[...html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)]
   .map(match=>match[1].trim())
   .filter(script=>script.includes('window.SterlingMediaExtras=Object.freeze'));
  expect(scripts,path+' must embed exactly one shared Extras script').toHaveLength(1);
  expect(scripts[0],path+' has a stale Surprise implementation').toBe(canonical);
 }
});
