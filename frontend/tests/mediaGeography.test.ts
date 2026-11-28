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
function setup(kind:'radio'|'tv'='radio',countryStatus?:'empty'|'disabled'){
 const dom=new JSDOM('<section id="discovery"></section>',{url:'https://sterling.example',runScripts:'outside-only',pretendToBeVisual:true});opened.push(dom);
 for(const file of ['discovery-data.js','discovery.js'])new Script(readFileSync(`media/${file}`,'utf8')).runInContext(dom.getInternalVMContext());
 const w=dom.window as any,play=vi.fn(),items=structuredClone(rows);
 w.HTMLCanvasElement.prototype.getContext=()=>null;
 const engine=w.SterlingDiscovery.create({kind,noun:kind==='tv'?'channel':'station',nouns:kind==='tv'?'channels':'stations',items:()=>items,key:(s:any)=>s.id,title:(s:any)=>s.title,art:()=>'',country:(s:any)=>s.country,region:(s:any)=>s.region,city:(s:any)=>s.city,languages:(s:any)=>s.languages,tags:(s:any)=>s.tags,pop:(s:any)=>s.pop,current:()=>items[6],play,
    ...(countryStatus?{ensureCountry:()=>Promise.resolve({status:countryStatus})}:{})});
 const canvas=w.document.querySelector('section');engine.mountCanvas(canvas);engine.renderCanvas();
 const click=(selector:string)=>{const b=canvas.querySelector(selector);expect(b,selector).not.toBeNull();b.click();};
 const keys=()=>Array.from(canvas.querySelectorAll('.sd-card')).map((e:any)=>e.dataset.key);
 const change=(selector:string,value:string)=>{const el=canvas.querySelector(selector);el.value=value;el.dispatchEvent(new w.Event('change',{bubbles:true}));};
 const search=async(text:string)=>{const el=canvas.querySelector('input');el.focus();el.value=text;el.dispatchEvent(new w.Event('input',{bubbles:true}));await new Promise(r=>setTimeout(r,120));};
 const country=async(name:string,iso:string)=>{await search(name);click('[data-iso='+iso+']');};
 return {w,engine,canvas,click,keys,play,items,change,search,country};
}
it.each(['radio','tv'] as const)('Atlas starts without a redundant %s discovery card and uses correct nouns',async kind=>{
  const {canvas,country}=setup(kind);
  const noun=kind==='tv'?'channels':'stations';
  expect(canvas.querySelector('[data-explore-start]')).toBeNull();
  expect(canvas.textContent).not.toContain('Discover '+noun+' worldwide');
  expect(canvas.querySelector('[data-explore-feedback]').textContent).toContain(noun);
  await country('Finland','fi');
  expect(canvas.querySelector('.sd-empty').textContent).toContain('No '+noun+' loaded');
});

it.each(['radio','tv'] as const)('Atlas %s country status uses the right media noun',async kind=>{
  const {canvas,country}=setup(kind,'empty');
  await country('Finland','fi');
  await new Promise(resolve=>setTimeout(resolve,0));
  expect(canvas.querySelector('.sd-country-status')?.textContent)
    .toContain('No working '+(kind==='tv'?'channels':'stations')+' returned for Finland.');
});

it('starts with icon controls and opens a dismissible country panel grouped by state',async()=>{
 const {canvas,country,click,keys,play}=setup();expect(canvas.querySelector('.sd-earth-toolbar').hidden).toBe(true);expect(canvas.querySelector('[data-result-panel]').hidden).toBe(true);expect(canvas.querySelector('[data-explore-view]')).toBeNull();
 await country('India','in');expect(keys()).toEqual([]);expect([...canvas.querySelectorAll('summary span')].map((e:any)=>e.textContent)).toEqual(['Andhra Pradesh','Telangana','Location not supplied']);
 click('[data-collapse-states]');expect(keys()).toHaveLength(4);click('[data-close-place]');expect(canvas.querySelector('[data-result-panel]').hidden).toBe(true);expect(play).not.toHaveBeenCalled();
});
it('filters supplied state/city and prioritises Telugu without inventing locations',async()=>{
 const {canvas,country,click,keys,change}=setup();await country('India','in');click('[data-toggle-filters]');expect(canvas.querySelector('[data-discovery-filter=lang]').options[1].value).toBe('telugu');
 change('[data-discovery-filter=region]','telangana');expect(keys()).toHaveLength(2);change('[data-discovery-filter=city]','hyderabad');expect(keys()).toEqual(['hy']);change('[data-discovery-filter=region]','andhra pradesh');expect(keys()).toEqual(['vi']);
 await country('Japan','jp');click('[data-toggle-filters]');expect(canvas.querySelector('[data-discovery-filter=region]')).toBeNull();expect(canvas.querySelector('.sd-location-note').textContent).toContain('not supplied');
});
it('keeps search and graphics stable through composition and catalog updates',async()=>{
 const {w,canvas,search,engine,keys,click}=setup();click('[data-open-search]');const input=canvas.querySelector('input'),globe=canvas.querySelector('[data-earth-canvas]');await search('hyderabad');expect(keys()).toEqual(['hy']);
 input.dispatchEvent(new w.CompositionEvent('compositionstart',{bubbles:true}));input.value='తెలుగు';engine.catalogueChanged();await new Promise(r=>setTimeout(r,80));expect(input.value).toBe('తెలుగు');input.dispatchEvent(new w.CompositionEvent('compositionend',{bubbles:true}));await new Promise(r=>setTimeout(r,120));expect(keys()).toHaveLength(3);expect(canvas.querySelector('input')).toBe(input);expect(canvas.querySelector('[data-earth-canvas]')).toBe(globe);
 await search('<img src=x onerror=alert(1)>');expect(keys()).toEqual([]);expect(canvas.querySelector('[onerror]')).toBeNull();
});
it('supports keyboard country selection, hiding search and adjustable results',async()=>{
 const {w,canvas,click,search}=setup();click('[data-open-search]');await search('India');const input=canvas.querySelector('input');input.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Enter',bubbles:true}));expect(canvas.querySelector('.sd-detail-head h3').textContent).toBe('India');expect(canvas.querySelector('.sd-earth-toolbar').hidden).toBe(true);
 click('[data-expand-results]');expect(canvas.querySelector('.sd-earth-scene').style.getPropertyValue('--sd-panel-size')).toBe('94%');click('[data-expand-results]');expect(canvas.querySelector('.sd-earth-scene').style.getPropertyValue('--sd-panel-size')).toBe('42%');
 const grip=canvas.querySelector('[data-panel-resize]');grip.dispatchEvent(new w.KeyboardEvent('keydown',{key:'End',bubbles:true}));expect(grip.getAttribute('aria-valuenow')).toBe('94');
});
it('browses every state with incremental station loading and no autoplay',async()=>{
 const {canvas,country,items,engine,click,keys,play}=setup();items.push(...Array.from({length:90},(_,i)=>({...items[0],id:'extra-'+i,title:'Extra '+i})));engine.catalogueChanged();await new Promise(r=>setTimeout(r,90));await country('India','in');click('[data-collapse-states]');expect(keys().length).toBeLessThan(30);click('[data-more-state=telangana]');expect(keys().length).toBeGreaterThan(60);expect(play).not.toHaveBeenCalled();click('.sd-card');expect(play).toHaveBeenCalledTimes(1);
});
it('keeps empty countries selectable and offers only accurate map styles',async()=>{
 const {canvas,country,click}=setup();await country('Finland','fi');expect(canvas.querySelector('.sd-empty').textContent).toContain('No stations loaded');click('[data-open-layers]');expect([...canvas.querySelectorAll('button[data-map-style]')].map((e:any)=>e.textContent)).toEqual(['Earth','Map','Satellite','Terrain']);click('[data-map-style=terrain]');expect(canvas.querySelector('[data-map-credit]').textContent).toContain('ASTER');expect(canvas.querySelector('.sd-map-layers').hidden).toBe(true);
});
it('round trips spherical and Mercator coordinates and picks land, ocean and dateline countries',()=>{
 const {w}=setup(),earth=w.SterlingEarth;
 for(const [lat,lon,iso] of [[22,79,'in'],[36,138,'jp'],[48,2,'fr'],[-15,-47,'br'],[40,-100,'us'],[60,100,'ru'],[-17.5,178,'fj']]){expect(earth.countryAt(lat,lon)).toBe(iso);const view={lon:lon+10,lat:lat-5};const p=earth.project(lat,lon,view),point=earth.unproject(p.x,p.y,view),flat=earth.mercator(lat,lon),back=earth.inverse(flat.x,flat.y);expect(point.lat).toBeCloseTo(lat,6);expect(point.lon).toBeCloseTo(lon,6);expect(back.lat).toBeCloseTo(lat,5);expect(back.lon).toBeCloseTo(lon,5);}
 expect(earth.countryAt(0,-140)).toBe('');expect(earth.unproject(2,0,{lon:0,lat:0})).toBeNull();
});

it.each(['radio','tv'] as const)('Atlas %s never recreates its retired intro after search, close or catalogue refresh',async kind=>{
 const {canvas,country,click,engine}=setup(kind);
 const assertClean=()=>{expect(canvas.querySelector('[data-explore-start]')).toBeNull();expect(canvas.querySelectorAll('[data-open-search]')).toHaveLength(1);};
 assertClean();click('[data-open-search]');assertClean();click('[data-close-search]');assertClean();
 await country('India','in');assertClean();click('[data-close-place]');assertClean();
 engine.catalogueChanged();await new Promise(r=>setTimeout(r,120));engine.renderCanvas();assertClean();
});

it('keeps compact TV globe controls active in landscape without restoring the start card',()=>{
 const css=readFileSync('media/discovery.css','utf8');
 expect(css).toContain('body[data-discovery-section=true] #tv-explore .sd-earth-controls {bottom:4px;gap:2px;}');
 expect(css).not.toMatch(/#tv-explore\s+body\[data-discovery-section=true\]/);
 expect(css).not.toContain('sd-explore-start');
});
