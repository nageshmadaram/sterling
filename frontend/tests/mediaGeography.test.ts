import {readFileSync} from 'node:fs';
import {Script} from 'node:vm';
import {JSDOM} from 'jsdom';
import {afterEach,expect,it,vi} from 'vitest';
const opened:JSDOM[]=[];
afterEach(()=>opened.splice(0).forEach(dom=>dom.window.close()));
const rows=[
 {id:'hy',title:'Hyderabad Telugu',country:'India',region:'Telangana',city:'Hyderabad',languages:['english','telugu'],tags:['news'],pop:1},
 {id:'wa',title:'Warangal Telugu',country:'India',region:'TELANGANA',city:'Warangal',languages:['telugu'],tags:['film'],pop:2},
 {id:'vi',title:'Vijayawada Telugu',country:'India',region:'Andhra Pradesh',city:'Vijayawada',languages:['telugu'],tags:['film'],pop:3},
 {id:'unknown',title:'India English',country:'India',region:'',city:'',languages:['english'],tags:['news'],pop:999},
 {id:'tokyo',title:'Tokyo Jazz',country:'Japan',region:'',city:'',languages:['japanese'],tags:['jazz'],pop:30},
 {id:'cn',title:'China News',country:'China',region:'',city:'',languages:['chinese'],tags:['news'],pop:20},
 {id:'paris',title:'Paris Jazz',country:'France',region:'',city:'',languages:['french'],tags:['jazz'],pop:100},
];
function setup(){
 const dom=new JSDOM('<section id="discovery"></section>',{url:'https://sterling.example',runScripts:'outside-only',pretendToBeVisual:true});opened.push(dom);
 for(const file of ['discovery-data.js','discovery.js'])new Script(readFileSync(`media/${file}`,'utf8')).runInContext(dom.getInternalVMContext());
 const w=dom.window as any,play=vi.fn(),items=structuredClone(rows);
 const engine=w.SterlingDiscovery.create({items:()=>items,key:(s:any)=>s.id,title:(s:any)=>s.title,art:()=>'',country:(s:any)=>s.country,region:(s:any)=>s.region,city:(s:any)=>s.city,languages:(s:any)=>s.languages,tags:(s:any)=>s.tags,pop:(s:any)=>s.pop,current:()=>items[6],play});
 const canvas=w.document.querySelector('section');engine.mountCanvas(canvas);engine.renderCanvas();
 const click=(selector:string)=>{const b=canvas.querySelector(selector);expect(b,selector).not.toBeNull();b.click();};
 const keys=()=>Array.from(canvas.querySelectorAll('.sd-card')).map((e:any)=>e.dataset.key);
 return {w,engine,canvas,click,keys,play,items};
}
it('drills Asia > India > state > city, groups stations and never autoplays',()=>{
 const {canvas,click,keys,play}=setup();click('.sd-places [data-zoom=AS]');
 expect(keys()).toEqual(expect.arrayContaining(['hy','tokyo','cn']));expect(keys()).not.toContain('paris');
 expect([...canvas.querySelectorAll('.sd-places [data-iso]')].slice(0,3).map((e:any)=>e.dataset.iso)).toEqual(['in','cn','jp']);
 click('.sd-places [data-iso=in]');expect(keys()).toHaveLength(4);
 expect(canvas.querySelector('.sd-location-note').textContent).toContain('1 station has no state');
 expect(canvas.querySelectorAll('.sd-category,.sd-language-chips,.sd-sounds')).toHaveLength(0);
 click('[data-toggle-filters]');expect(canvas.querySelector('[data-discovery-filter=lang]').options[1].value).toBe('telugu');
 expect([...canvas.querySelector('[data-discovery-filter=tag]').options].map((o:any)=>o.value)).toEqual(expect.arrayContaining(['news','film']));
 click('[data-region=telangana]');expect(keys()).toEqual(expect.arrayContaining(['hy','wa']));expect(keys()).toHaveLength(2);
 click('[data-city=hyderabad]');expect(keys()).toEqual(['hy']);click('[data-place=country]');expect(keys()).toHaveLength(4);
 click('[data-place=world]');expect(canvas.querySelector('[data-zoom=AS]')).not.toBeNull();expect(play).not.toHaveBeenCalled();
});
it('searches country and city metadata, retains focus and safely handles no matches',async()=>{
 const {w,canvas,click,keys}=setup();
 const search=async(text:string)=>{const input=canvas.querySelector('input');input.focus();input.value=text;input.dispatchEvent(new w.Event('input',{bubbles:true}));await new Promise(r=>setTimeout(r,120));expect(w.document.activeElement).toBe(canvas.querySelector('input'));};
 await search('Japan');expect(keys()).toEqual(['tokyo']);click('.sd-places [data-iso=jp]');expect(keys()).toEqual(['tokyo']);
 click('[data-place=world]');await search('hyderabad');expect(keys()).toEqual(['hy']);
 await search('<img src=x onerror=alert(1)>');expect(keys()).toEqual([]);expect(canvas.querySelector('input').value).toContain('<img');expect(canvas.querySelector('[onerror]')).toBeNull();
 await search('');expect(canvas.querySelectorAll('.sd-places [data-zoom]').length).toBeGreaterThan(0);
});
it('scopes Voices and Orbit to the location and puts Telugu above popularity',()=>{
 const {canvas,click,keys,play}=setup();click('[data-zoom=AS]');click('.sd-places [data-iso=in]');click('[data-lens=voices]');
 expect(canvas.querySelector('.sd-voice').dataset.lang).toBe('telugu');click('.sd-voice[data-lang=telugu]');expect(keys()).toHaveLength(3);expect(keys()).not.toContain('unknown');
 click('[data-lens=orbit]');expect(canvas.querySelector('.sd-orbit-caption strong').textContent).not.toBe('Paris Jazz');
 for(const node of canvas.querySelectorAll('.sd-orb'))expect(['hy','wa','vi']).toContain(node.dataset.key);
 expect(play).not.toHaveBeenCalled();click('.sd-card');expect(play).toHaveBeenCalledTimes(1);
});
it('retains stations with missing city information without inventing cities',async()=>{
 const {canvas,items,engine,click,keys}=setup();items[0].city='';items[1].city='';engine.catalogueChanged();await new Promise(r=>setTimeout(r,70));
 click('[data-zoom=AS]');click('.sd-places [data-iso=in]');click('[data-region=telangana]');expect(keys()).toHaveLength(2);expect(canvas.querySelector('[data-city]')).toBeNull();expect(canvas.querySelector('.sd-location-note').textContent).toContain('no city');
});
it('supports keyboard tabs, native Telugu search and composition without losing the input',async()=>{
 const {w,canvas,click,keys}=setup();
 const atlas=canvas.querySelector('[role=tab][data-lens=atlas]');atlas.focus();atlas.dispatchEvent(new w.KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}));
 expect(canvas.querySelector('[role=tab][aria-selected=true]').dataset.lens).toBe('voices');expect(w.document.activeElement.dataset.lens).toBe('voices');
 click('[data-lens=atlas]');click('[data-zoom=AS]');click('.sd-places [data-iso=jp]');
 const input=canvas.querySelector('input');input.focus();input.value='తెలుగు';input.dispatchEvent(new w.InputEvent('input',{bubbles:true,isComposing:true}));
 expect(canvas.querySelector('input')).toBe(input);expect(keys()).toEqual(['tokyo']);
 input.dispatchEvent(new w.CompositionEvent('compositionend',{bubbles:true}));await new Promise(r=>setTimeout(r,120));
 expect(keys()).toEqual(expect.arrayContaining(['hy','wa','vi']));expect(keys()).toHaveLength(3);expect(canvas.querySelector('.sd-breadcrumb').textContent).toBe('World');
});
it('keeps map controls stable during playback refresh, even with an out-of-scope playing station',async()=>{
 const {canvas,engine,click}=setup();await new Promise(r=>setTimeout(r,60));
 let header=canvas.firstElementChild;engine.refresh();await new Promise(r=>setTimeout(r,40));expect(canvas.firstElementChild).toBe(header);
 click('[data-zoom=AS]');click('.sd-places [data-iso=in]');click('[data-lens=orbit]');
 header=canvas.firstElementChild;engine.refresh();await new Promise(r=>setTimeout(r,40));expect(canvas.firstElementChild).toBe(header);
});

it('finds countries with no loaded stations and keeps one search input across updates',async()=>{
 const {w,canvas,engine,keys,click}=setup(),input=canvas.querySelector('input');input.value='Finland';input.dispatchEvent(new w.Event('input',{bubbles:true}));await new Promise(r=>setTimeout(r,120));
 expect(canvas.querySelector('input')).toBe(input);expect(keys()).toHaveLength(0);expect(canvas.querySelector('[data-iso=fi]')).not.toBeNull();click('[data-iso=fi]');expect(canvas.querySelector('.sd-empty').textContent).toContain('loaded catalogue');
 input.focus();input.dispatchEvent(new w.CompositionEvent('compositionstart',{bubbles:true}));input.value='తెలుగు';engine.catalogueChanged();await new Promise(r=>setTimeout(r,80));expect(input.value).toBe('తెలుగు');expect(canvas.querySelector('input')).toBe(input);
 input.dispatchEvent(new w.CompositionEvent('compositionend',{bubbles:true}));await new Promise(r=>setTimeout(r,120));expect(keys()).toHaveLength(3);
});
it('starts without station clutter and reveals language/category controls only on demand',()=>{
 const {w,canvas,click,keys}=setup();expect(keys()).toHaveLength(0);expect(canvas.querySelectorAll('.sd-toolbar,.sd-step,.sd-category,.sd-sounds,.sd-language-chips')).toHaveLength(0);expect(canvas.querySelectorAll('.sd-places button')).toHaveLength(6);
 click('[data-zoom=AS]');click('.sd-places [data-iso=in]');expect(canvas.querySelector('.sd-filter-panel').hidden).toBe(true);expect(canvas.querySelectorAll('.sd-geography .sd-places button').length).toBeLessThanOrEqual(7);
 click('[data-toggle-filters]');const select=canvas.querySelector('[data-discovery-filter=lang]');expect(select.options[1].value).toBe('telugu');select.value='telugu';select.dispatchEvent(new w.Event('change',{bubbles:true}));expect(keys()).toHaveLength(3);
 const category=canvas.querySelector('[data-discovery-filter=tag]');category.value='film';category.dispatchEvent(new w.Event('change',{bubbles:true}));expect(keys()).toHaveLength(2);
 click('[data-toggle-filters]');expect(canvas.querySelector('.sd-filter-panel').hidden).toBe(true);expect(canvas.querySelector('.sd-active-filters').textContent).toContain('Telugu');
});
it('does not retain previous Orbit cards when the next country has no stations',async()=>{
 const {w,canvas,click,keys}=setup();click('[data-zoom=AS]');click('.sd-places [data-iso=in]');click('[data-lens=orbit]');expect(keys().length).toBeGreaterThan(0);click('[data-lens=atlas]');
 const input=canvas.querySelector('input');input.value='Finland';input.dispatchEvent(new w.Event('input',{bubbles:true}));await new Promise(r=>setTimeout(r,120));click('[data-iso=fi]');click('[data-lens=orbit]');expect(keys()).toHaveLength(0);
});
