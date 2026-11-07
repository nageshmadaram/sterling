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
 w.HTMLCanvasElement.prototype.getContext=()=>null;
 const engine=w.SterlingDiscovery.create({items:()=>items,key:(s:any)=>s.id,title:(s:any)=>s.title,art:()=>'',country:(s:any)=>s.country,region:(s:any)=>s.region,city:(s:any)=>s.city,languages:(s:any)=>s.languages,tags:(s:any)=>s.tags,pop:(s:any)=>s.pop,current:()=>items[6],play});
 const canvas=w.document.querySelector('section');engine.mountCanvas(canvas);engine.renderCanvas();
 const click=(selector:string)=>{const b=canvas.querySelector(selector);expect(b,selector).not.toBeNull();b.click();};
 const keys=()=>Array.from(canvas.querySelectorAll('.sd-card')).map((e:any)=>e.dataset.key);
 const change=(selector:string,value:string)=>{const el=canvas.querySelector(selector);el.value=value;el.dispatchEvent(new w.Event('change',{bubbles:true}));};
 const search=async(text:string)=>{const el=canvas.querySelector('input');el.focus();el.value=text;el.dispatchEvent(new w.Event('input',{bubbles:true}));await new Promise(r=>setTimeout(r,120));};
 const country=async(name:string,iso:string)=>{await search(name);click('[data-iso='+iso+']');};
 return {w,engine,canvas,click,keys,play,items,change,search,country};
}
it('starts with only a globe, search and view selector; reveals one dismissible country panel',async()=>{
 const {canvas,country,click,keys,play}=setup();
 expect(canvas.querySelector('[data-result-panel]').hidden).toBe(true);expect(keys()).toEqual([]);
 expect(canvas.querySelectorAll('.sd-places,.sd-breadcrumb,.sd-lenses,.sd-language-chips,.sd-category')).toHaveLength(0);
 expect(canvas.querySelectorAll('[data-earth-canvas]')).toHaveLength(1);
 await country('India','in');expect(keys()).toHaveLength(4);expect(canvas.querySelector('.sd-detail-head h3').textContent).toBe('India');
 expect(canvas.querySelector('.sd-filter-panel').hidden).toBe(true);click('[data-close-place]');expect(canvas.querySelector('[data-result-panel]').hidden).toBe(true);expect(play).not.toHaveBeenCalled();
});
it('filters country by state, city, language and category only when requested',async()=>{
 const {canvas,country,click,keys,change,play}=setup();await country('India','in');click('[data-toggle-filters]');
 expect(canvas.querySelector('[data-discovery-filter=lang]').options[1].value).toBe('telugu');
 change('[data-discovery-filter=region]','telangana');expect(keys()).toEqual(expect.arrayContaining(['hy','wa']));expect(keys()).toHaveLength(2);
 change('[data-discovery-filter=city]','hyderabad');expect(keys()).toEqual(['hy']);
 change('[data-discovery-filter=region]','andhra pradesh');expect(keys()).toEqual(['vi']);
 click('[data-reset-filters]');expect(keys()).toHaveLength(4);change('[data-discovery-filter=lang]','telugu');change('[data-discovery-filter=tag]','film');expect(keys()).toHaveLength(2);expect(play).not.toHaveBeenCalled();
});
it('offers at most five search results, keeps input and globe stable and safely escapes queries',async()=>{
 const {w,canvas,search,click,keys}=setup(),input=canvas.querySelector('input'),globe=canvas.querySelector('canvas');
 await search('Japan');expect(canvas.querySelectorAll('[role=option]')).toHaveLength(1);expect(canvas.querySelector('[data-result-panel]').hidden).toBe(true);
 expect(w.document.activeElement).toBe(input);click('[data-iso=jp]');expect(keys()).toEqual(['tokyo']);
 await search('hyderabad');expect(keys()).toEqual(['hy']);expect(canvas.querySelectorAll('[role=option]').length).toBeLessThanOrEqual(5);
 await search('<img src=x onerror=alert(1)>');expect(keys()).toEqual([]);expect(canvas.querySelector('[onerror]')).toBeNull();expect(canvas.querySelector('input')).toBe(input);expect(canvas.querySelector('canvas')).toBe(globe);
});
it('keeps Voices Telugu first and scopes Orbit to the chosen country without autoplay',async()=>{
 const {canvas,country,click,keys,change,play}=setup();await country('India','in');change('[data-explore-view]','voices');
 expect(canvas.querySelector('.sd-voice').dataset.lang).toBe('telugu');click('.sd-voice[data-lang=telugu]');expect(keys()).toHaveLength(3);
 change('[data-explore-view]','orbit');expect(canvas.querySelector('.sd-orbit-caption strong').textContent).not.toBe('Paris Jazz');
 for(const node of canvas.querySelectorAll('.sd-orb'))expect(['hy','wa','vi']).toContain(node.dataset.key);
 expect(play).not.toHaveBeenCalled();click('.sd-card');expect(play).toHaveBeenCalledTimes(1);
});
it('retains entries lacking location data without fabricating state or city choices',async()=>{
 const {canvas,country,click,keys}=setup();await country('Japan','jp');click('[data-toggle-filters]');expect(keys()).toEqual(['tokyo']);
 expect(canvas.querySelector('[data-discovery-filter=region]')).toBeNull();expect(canvas.querySelector('[data-discovery-filter=city]')).toBeNull();expect(canvas.querySelector('.sd-location-note').textContent).toContain('not supplied');
});
it('supports keyboard search selection and native Telugu composition without replacing input',async()=>{
 const {w,canvas,search,keys}=setup();await search('Japan');const input=canvas.querySelector('input');
 input.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Enter',bubbles:true}));expect(keys()).toEqual(['tokyo']);expect(input.getAttribute('aria-expanded')).toBe('false');
 input.focus();input.dispatchEvent(new w.CompositionEvent('compositionstart',{bubbles:true}));input.value='తెలుగు';input.dispatchEvent(new w.InputEvent('input',{bubbles:true,isComposing:true}));expect(keys()).toEqual(['tokyo']);
 input.dispatchEvent(new w.CompositionEvent('compositionend',{bubbles:true}));await new Promise(r=>setTimeout(r,120));expect(keys()).toEqual(expect.arrayContaining(['hy','wa','vi']));expect(canvas.querySelector('input')).toBe(input);
 input.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape',bubbles:true}));expect(input.value).toBe('');
});
it('allows countries absent from the catalogue and preserves input during catalogue updates',async()=>{
 const {w,canvas,country,engine,keys}=setup();await country('Finland','fi');expect(keys()).toHaveLength(0);expect(canvas.querySelector('.sd-empty').textContent).toContain('No stations loaded');
 const input=canvas.querySelector('input');input.focus();input.dispatchEvent(new w.CompositionEvent('compositionstart',{bubbles:true}));input.value='తెలుగు';engine.catalogueChanged();await new Promise(r=>setTimeout(r,80));expect(input.value).toBe('తెలుగు');expect(canvas.querySelector('input')).toBe(input);
 input.dispatchEvent(new w.CompositionEvent('compositionend',{bubbles:true}));await new Promise(r=>setTimeout(r,120));expect(keys()).toHaveLength(3);
});
it('preserves globe and controls on playback refresh and clears Orbit on empty country',async()=>{
 const {canvas,country,engine,keys,change}=setup();await country('India','in');change('[data-explore-view]','orbit');expect(keys().length).toBeGreaterThan(0);
 const input=canvas.querySelector('input'),globe=canvas.querySelector('canvas');engine.refresh();await new Promise(r=>setTimeout(r,60));expect(canvas.querySelector('input')).toBe(input);expect(canvas.querySelector('canvas')).toBe(globe);
 await country('Finland','fi');change('[data-explore-view]','orbit');expect(keys()).toHaveLength(0);
});
it('uses spherical projection with geographic hit testing, ocean and dateline support',()=>{
 const {w}=setup(),earth=w.SterlingEarth;
 for(const [lat,lon,iso] of [[22,79,'in'],[36,138,'jp'],[48,2,'fr'],[-15,-47,'br'],[40,-100,'us'],[60,100,'ru'],[-17.5,178,'fj']]){
  expect(earth.countryAt(lat,lon)).toBe(iso);const view={lon:lon+10,lat:lat-5};const p=earth.project(lat,lon,view),point=earth.unproject(p.x,p.y,view);expect(point.lat).toBeCloseTo(lat,6);expect(point.lon).toBeCloseTo(lon,6);
 }
 expect(earth.countryAt(0,-140)).toBe('');expect(earth.unproject(2,0,{lon:0,lat:0})).toBeNull();
});
