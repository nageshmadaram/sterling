/* SterlingDiscovery: one relatedness engine and one exploration surface for
   both Radio and TV. Each player passes an adapter (how to read an item, play
   it, and who is current); nothing here knows about streams or storage.

   - Smart queue: "More like this" is diversified (MMR) so it is never ten
     stations of one network, plus "same language, new sound" and "same sound,
     elsewhere" sections. Every pick carries the reason it was chosen.
   - Explore canvas: three linked lenses instead of filter fields.
     Atlas (where), Voices (which language, in its own script), Orbit (what is
     alike). Choices compose into one trail and one shelf. */
(()=>{
 const D=window.SterlingDiscoveryData;if(!D)return;
 const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const fold=value=>String(value||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').trim().toLowerCase().replace(/\s+/g,' ');
 const placeTitle=value=>D.title(String(value||'').toLocaleLowerCase());
 const languageOrder=(a,b)=>Number(b==='telugu')-Number(a==='telugu');
 const idle=fn=>(window.requestIdleCallback||(cb=>setTimeout(cb,30)))(fn,{timeout:600});
 // Sterling Glyphs (CSS masks from /media/glyphs.css).
 const svgIcon=name=>`<i class="sg sg-${name}" aria-hidden="true"></i>`;
 const ICON={atlas:'globe',voices:'chat',orbit:'astro',shuffle:'shuffle',play:'play',close:'close',back:'chevron-left'};

 function create(adapter){
  const noun=adapter.noun||'station',nouns=adapter.nouns||noun+'s',uid='sd-'+(adapter.kind||'media');
  const profiles=new WeakMap(),artworks=new WeakMap();
  function art(raw){const source=(raw.artwork||raw.logo||'')+'|'+adapter.title(raw),saved=artworks.get(raw);if(saved?.source===source)return saved.value;const value=adapter.art(raw)||'';artworks.set(raw,{source,value});return value;}
  let index=null,indexKey='',seed=0,catalogRevision=0;
  function profile(raw){
   let p=profiles.get(raw);const stamp=[adapter.title(raw),adapter.country(raw),adapter.region?.(raw),adapter.city?.(raw),adapter.pop?.(raw),adapter.facet?.(raw),(adapter.languages(raw)||[]).join(','),(adapter.tags(raw)||[]).join(',')].join('|');if(p?.stamp===stamp)return p;
   const c=D.country(adapter.country(raw));
   const rawTags=adapter.tags(raw)||[];
   const langs=[...new Set([...(adapter.languages(raw)||[]),...rawTags.filter(D.isLanguage)].map(D.language).filter(Boolean))].sort(languageOrder);
   const region=String(adapter.region?.(raw)||'').trim(),city=String(adapter.city?.(raw)||'').trim();
   const tags=[...new Set(rawTags.filter(t=>!D.isLanguage(t)).map(D.tag).filter(Boolean))].slice(0,12);
   p={raw,stamp,word:firstWord(adapter.title(raw)),region,city,regionKey:fold(region),cityKey:fold(city),search:fold([adapter.title(raw),c?.name,c?.iso,region,city,...langs,...langs.map(D.nativeName)].join(' ')),key:adapter.key(raw),title:adapter.title(raw)||'',iso:c?.iso||'',continent:c?.continent||'',langs,tags,network:'',pop:+adapter.pop?.(raw)||0,facet:adapter.facet?.(raw)||''};
   profiles.set(raw,p);return p;
  }
  const firstWord=title=>(String(title).toLowerCase().match(/^[\p{L}\p{N}]+(?:\s+[\p{L}\p{N}]+)?/u)||[''])[0];
  function build(){
   const items=adapter.items()||[];
   const key=items.length+'|'+(items[0]&&adapter.key(items[0]))+'|'+(items.at(-1)&&adapter.key(items.at(-1)))+'|'+catalogRevision;
   if(index&&key===indexKey)return index;
   const byLang=new Map(),byIso=new Map(),byTag=new Map(),networks=new Map(),list=[];
   const push=(map,k,p)=>{let a=map.get(k);if(!a)map.set(k,a=[]);a.push(p);};
   for(const raw of items){if(!raw)continue;const p=profile(raw);list.push(p);
    for(const l of p.langs)push(byLang,l,p);if(p.iso)push(byIso,p.iso,p);for(const t of p.tags)push(byTag,t,p);
    const w=p.word;if(w)networks.set(w,(networks.get(w)||0)+1);}
   // A leading word shared by several items (AIR, BBC, SomaFM, Zee) is a network.
   for(const p of list){const w=p.word;p.network=w&&networks.get(w)>=3?w:'';}
   const byPop=(a,b)=>b.pop-a.pop;for(const map of [byLang,byIso,byTag])for(const a of map.values())a.sort(byPop);
   list.sort(byPop);
   index={list,byLang,byIso,byTag,key};indexKey=key;neighbourCache.clear();return index;
  }
  function taste(){
   const weights=new Map();
   for(const [raw,w] of [...(adapter.liked?.()||[]).map(r=>[r,2]),...(adapter.recent?.()||[]).slice(0,30).map(r=>[r,1])]){
    if(!raw)continue;const p=profile(raw);for(const t of p.tags)weights.set(t,(weights.get(t)||0)+w);for(const l of p.langs)weights.set('lang:'+l,(weights.get('lang:'+l)||0)+w);}
   return weights;
  }
  // Score and explain one candidate against an anchor.
  function score(a,b,personal){
   let s=0,reason='',best=0;const note=(v,text)=>{s+=v;if(v>best){best=v;reason=text;}};
   const sharedLang=a.langs.find(l=>b.langs.includes(l));const shared=a.tags.filter(t=>b.tags.includes(t));
   const flavour=b.tags.find(t=>!shared.includes(t));
   // Language alone is the weakest explanation; add what makes this pick different.
   if(sharedLang)note(4,D.nativeName(sharedLang)+(flavour?' · '+D.title(flavour):b.iso&&b.iso!==a.iso?' · '+(D.countryByIso(b.iso)?.name||''):''));
   if(shared.length)note(4.2*shared.length/Math.sqrt(Math.max(1,a.tags.length)*Math.max(1,b.tags.length))+(sharedLang?.01:0),(sharedLang?D.nativeName(sharedLang)+' · ':'')+shared.slice(0,2).map(D.title).join(' · '));
   if(a.iso&&a.iso===b.iso)note(2,'Also from '+(D.countryByIso(a.iso)?.name||a.iso.toUpperCase()));
   else if(a.continent&&a.continent===b.continent)s+=.5;
   if(a.network&&a.network===b.network)note(1.5,'Same network · '+D.title(a.network));
   if(a.facet&&a.facet===b.facet)s+=1;
   s+=Math.log1p(Math.max(0,b.pop))*.15;
   if(personal?.size){let bonus=0;for(const t of b.tags)bonus+=Math.min(.5,(personal.get(t)||0)*.1);if(bonus>.6)note(Math.min(1.5,bonus),'Matches your taste');}
   return {s,reason:reason||'Popular pick'};
  }
  const likeness=(a,b)=>(a.network&&a.network===b.network?1:0)+(a.tags.some(t=>b.tags.includes(t))?.5:0)+(a.iso&&a.iso===b.iso?.3:0);
  function candidates(anchor,ix,cap=2600){
   const out=new Set();const take=(arr,n)=>{if(!arr)return;for(let i=0;i<arr.length&&i<n;i++)out.add(arr[i]);};
   for(const l of anchor.langs)take(ix.byLang.get(l),1400);
   for(const t of anchor.tags.slice(0,6))take(ix.byTag.get(t),500);
   if(anchor.iso)take(ix.byIso.get(anchor.iso),700);
   if(out.size<300)take(ix.list,600);
   out.delete(anchor);const list=[...out];return list.length>cap?list.slice(0,cap):list;
  }
  /** Diversified related items: [{item, reason}] */
  function related(anchorRaw,{limit=12,exclude=new Set(),lambda=.72,pool=null}={}){
   const ix=build();if(!anchorRaw&&!ix.list.length)return [];
   const anchor=anchorRaw?profile(anchorRaw):ix.list[0];const personal=taste();
   const scored=(pool||candidates(anchor,ix)).filter(p=>p!==anchor&&p.key!==anchor.key&&!exclude.has(p.key)).map(p=>({p,...score(anchor,p,personal)}));
   scored.sort((x,y)=>y.s-x.s);const top=scored.slice(0,Math.max(60,limit*8));if(!top.length)return [];
   const max=top[0].s||1,picked=[];
   // Rotate among near-ties so "Shuffle" and each anchor give fresh picks.
   if(seed)for(let i=top.length-1;i>0;i--){const j=Math.max(0,i-((seed*7+i)%3));[top[i],top[j]]=[top[j],top[i]];}
   while(picked.length<limit&&top.length){
    let bi=0,bv=-Infinity;
    for(let i=0;i<top.length;i++){const c=top[i];let sim=0;for(const q of picked)sim=Math.max(sim,likeness(c.p,q.p));const v=lambda*c.s/max-(1-lambda)*sim;if(v>bv){bv=v;bi=i;}}
    picked.push(top.splice(bi,1)[0]);
   }
   return picked.map(x=>({item:x.p.raw,reason:x.reason,key:x.p.key}));
  }
  /** Queue sections for the side rail. */
  function queue(anchorRaw){
   const ix=build();const anchor=anchorRaw?profile(anchorRaw):ix.list[0];if(!anchor)return [];
   const recent=new Set((adapter.recent?.()||[]).slice(0,6).map(adapter.key));const used=new Set([anchor.key,...recent]);
   const take=rows=>{const out=rows.filter(r=>!used.has(r.key));out.forEach(r=>used.add(r.key));return out;};
   const sections=[{id:'like',title:'More like this',hint:anchor.title,items:take(related(anchorRaw,{limit:8,exclude:used}))}];
   const lang=anchor.langs[0];
   if(lang){const pool=(ix.byLang.get(lang)||[]).slice(0,1500).filter(p=>!p.tags.some(t=>anchor.tags.includes(t))&&p.network!==anchor.network);
    sections.push({id:'lang',title:'Same language, new sound',hint:D.nativeName(lang),items:take(related(anchorRaw,{limit:6,exclude:used,pool,lambda:.45}).map(r=>({...r,reason:(profile(r.item).tags[0]?D.title(profile(r.item).tags[0])+' · ':'')+D.nativeName(lang)})))});}
   const spread=t=>{const set=new Set();for(const p of (ix.byTag.get(t)||[]).slice(0,2000))if(p.iso)set.add(p.iso);return set.size;};
   const tag=anchor.tags.map(t=>[t,spread(t)]).filter(([,n])=>n>=3).sort((x,y)=>y[1]-x[1])[0]?.[0];
   if(tag){const pool=(ix.byTag.get(tag)||[]).slice(0,1500).filter(p=>p.iso!==anchor.iso);
    sections.push({id:'world',title:D.title(tag)+' around the world',hint:'Same sound, elsewhere',items:take(related(anchorRaw,{limit:6,exclude:used,pool,lambda:.4}).map(r=>{const c=D.countryByIso(profile(r.item).iso);return {...r,reason:c?D.flag(c.iso)+' '+c.name:r.reason};}))});}
   const personal=taste();
   if(personal.size){const favourite=[...personal].filter(([k])=>!k.startsWith('lang:')&&!anchor.tags.includes(k)).sort((a,b)=>b[1]-a[1])[0]?.[0];
    if(favourite){const pool=(ix.byTag.get(favourite)||[]).slice(0,600);sections.push({id:'taste',title:'Because you like '+D.title(favourite),hint:'From your listening',items:take(related(pool[0]?.raw||anchorRaw,{limit:4,exclude:used,pool}).map(r=>({...r,reason:'Your taste · '+D.title(favourite)})))});}}
   return sections.filter(s=>s.items.length);
  }

  // ── Explore canvas ─────────────────────────────────────────────────────────
  const neighbourCache=new Map();
  function languageNeighbours(lang,ix){
   if(neighbourCache.has(lang))return neighbourCache.get(lang);
   const vector=l=>{const v=new Map();for(const p of (ix.byLang.get(l)||[]).slice(0,4000))if(p.iso)v.set(p.iso,(v.get(p.iso)||0)+1);return v;};
   const base=vector(lang),norm=v=>Math.sqrt([...v.values()].reduce((s,x)=>s+x*x,0))||1,bn=norm(base);
   const out=[...ix.byLang].filter(([l,list])=>l!==lang&&list.length>=3).sort((a,b)=>b[1].length-a[1].length).slice(0,90).map(([l])=>{const v=vector(l);let dot=0;for(const [k,x] of v)dot+=x*(base.get(k)||0);return [l,dot/(bn*norm(v))];}).filter(([,s])=>s>.05).sort((a,b)=>languageOrder(a[0],b[0])||b[1]-a[1]).slice(0,5).map(([l])=>l);
   neighbourCache.set(lang,out);return out;
  }
  let canvas=null,state={lens:'atlas',iso:'',lang:'',tag:'',zoom:'',region:'',city:'',query:''},shelfLimit=36,placeLimit=24,searchTimer=0,searchPending=false,countryRequest=null,countryToken=0,composing=false,mapOpen=true,orbitAnchor=null,orbitShown='';
  const selections=new Map();let selectionIndex='';
  function selection(ix,omit=[]){
   if(selectionIndex!==ix.key){selections.clear();selectionIndex=ix.key;}
   const filter=Object.fromEntries(['zoom','iso','region','city','lang','tag','query'].map(k=>[k,omit.includes(k)?'':state[k]]));
   const key=JSON.stringify(filter);if(selections.has(key))return selections.get(key);
   const q=fold(filter.query),country=D.country(q),tokens=q.split(' ').filter(Boolean);
   const pool=filter.iso?ix.byIso.get(filter.iso)||[]:filter.lang?ix.byLang.get(filter.lang)||[]:filter.tag?ix.byTag.get(filter.tag)||[]:ix.list;
   const list=pool.filter(p=>(!filter.zoom||p.continent===filter.zoom)&&(!filter.iso||p.iso===filter.iso)
    &&(!filter.region||p.regionKey===filter.region)&&(!filter.city||p.cityKey===filter.city)
    &&(!filter.lang||p.langs.includes(filter.lang))&&(!filter.tag||p.tags.includes(filter.tag))
    &&(!q||(country?p.iso===country.iso:tokens.every(token=>p.search.includes(token)))));
   // Selections are shared by map counts, choices and results in this render.
   if(selections.size>24)selections.clear();selections.set(key,list);return list;
  }
  const CONTINENTS={AS:'Asia',EU:'Europe',AF:'Africa',NA:'North America',SA:'South America',OC:'Oceania'};
  function geography(ix){
   const c=D.countryByIso(state.iso),rows=selection(ix,['lang','tag']),next=state.iso?(state.region?'city':'region'):'iso';
   const counts=new Map();
   for(const p of rows){const key=next==='iso'?p.iso:p[next+'Key'];if(!key)continue;const label=next==='iso'?D.countryByIso(key)?.name:placeTitle(p[next]);if(!label)continue;const entry=counts.get(key)||{label,n:0};entry.n++;counts.set(key,entry);}
   // A known country must remain searchable even when its source has no
   // stations loaded. Keep zero counts honest rather than returning silence.
   if(next==='iso')for(const country of (D.countries?.()||[])){
    if(state.zoom&&country.continent!==state.zoom)continue;
    const q=fold(state.query),exact=D.country(q);
    if(q&&!(exact?exact.iso===country.iso:q.split(' ').every(t=>fold(country.name+' '+country.iso).includes(t))))continue;
    if(!counts.has(country.iso))counts.set(country.iso,{label:country.name,n:0});
   }
   const crumb=(level,label)=>`<div class="sd-step"><span>${{continent:'Continent',country:'Country',region:'State / region'}[level]||'Location'}</span><button type="button" data-place="${level}" aria-label="Change ${esc(label)}">${esc(label)}</button></div>`;
   const trail=['<button type="button" data-place="world">World</button>',state.zoom&&crumb('continent',CONTINENTS[state.zoom]),c&&crumb('country',D.flag(c.iso)+' '+c.name),state.region&&crumb('region',placeTitle(state.region)),state.city&&`<div class="sd-step" aria-current="location"><span>City</span><strong>${esc(placeTitle(state.city))}</strong></div>`].filter(Boolean).join('');
   const chips=!state.iso&&!state.zoom&&!state.query?Object.entries(CONTINENTS).map(([key,label])=>{const n=ix.list.filter(p=>p.continent===key).length;return `<button type="button" data-zoom="${key}">${label}<small>${n.toLocaleString()}</small></button>`;}).join(''):[...counts].sort((a,b)=>b[1].n-a[1].n||a[1].label.localeCompare(b[1].label)).slice(0,placeLimit).map(([key,{label,n}])=>`<button type="button" data-${next}="${esc(key)}">${next==='iso'?D.flag(key)+' ':''}${esc(label)}<small>${n.toLocaleString()}</small></button>`).join('');
   const missing=state.iso&&!state.city?rows.filter(p=>!p[next+'Key']).length:0;
   return `<section class="sd-geography" aria-label="Location choices"><nav class="sd-breadcrumb" aria-label="Selected location">${trail}</nav><div class="sd-place-heading"><h3>${state.query?'Matching countries':state.city?'Selected city':next==='region'?(counts.size?'Choose a state or region':'No state or region details supplied'):next==='city'?(counts.size?'Choose a city':'No city details supplied'):state.zoom?'Choose a country in '+CONTINENTS[state.zoom]:'Choose a continent'}</h3>${counts.size?`<span>${counts.size.toLocaleString()} ${counts.size===1?'place':'places'}</span>`:''}</div><div class="sd-places" aria-label="${state.city?'Selected city':next==='region'?'States and regions':next==='city'?'Cities':'Countries and continents'}">${state.city?'':chips}</div>${missing?`<p class="sd-location-note">${missing.toLocaleString()} ${esc(missing===1?noun:nouns)} ${missing===1?'has':'have'} no ${next==='region'?'state / region':'city'} listed by the source. ${missing===1?'It stays':'They stay'} in this location’s results.</p>`:''}${!rows.length?'<p class="sd-empty">No matches in the loaded catalogue. Try another place or check station sources in player settings.</p>':''}${!state.city&&counts.size>placeLimit&&(state.iso||state.zoom||state.query)?`<button type="button" class="sd-more" data-more-places>Show ${Math.min(24,counts.size-placeLimit)} more places</button>`:''}</section>`;

  }
  const VIEW={W:1000,H:470,top:80,bottom:-58};
  const project=(lat,lon)=>[(lon+180)/360*VIEW.W,(VIEW.top-lat)/(VIEW.top-VIEW.bottom)*VIEW.H];
  // Rough continent outlines (lon,lat), sampled into a dotted land backdrop once.
  const LAND=['-168,66 -162,70 -140,70 -125,72 -95,73 -80,73 -62,62 -55,52 -66,45 -70,42 -76,35 -81,31 -80,25 -82,29 -90,30 -97,27 -97,21 -92,18 -88,15 -83,9 -78,8 -80,7 -86,12 -92,14 -100,17 -105,20 -110,24 -115,30 -118,34 -124,40 -124,48 -130,54 -138,59 -150,60 -158,57 -165,60',
   '-73,78 -60,82 -30,83 -20,80 -20,72 -40,65 -45,60 -52,64 -58,70 -68,76','-24,64 -14,64 -14,66 -22,66',
   '-80,9 -72,12 -62,10 -52,5 -50,0 -35,-5 -35,-9 -39,-15 -41,-22 -48,-26 -53,-34 -58,-38 -63,-41 -65,-47 -68,-52 -72,-54 -75,-50 -74,-42 -71,-30 -70,-18 -76,-14 -81,-6 -80,1 -78,7',
   '-10,36 -9,43 -2,44 -4,48 2,51 5,53 8,54 8,57 5,58 5,62 12,66 18,70 28,71 40,68 60,69 60,55 50,46 40,46 36,45 29,41 26,40 22,37 20,40 16,38 12,44 8,44 3,42 0,38 -6,36',
   '-6,50 1,51 2,53 -1,55 -2,58 -5,58 -6,56 -5,54 -3,52','-10,52 -6,52 -6,55 -10,54',
   '-17,15 -17,21 -13,27 -10,30 -6,35 10,37 11,33 20,31 25,32 32,31 34,28 38,22 43,12 51,12 51,10 44,1 40,-3 40,-10 40,-15 35,-20 35,-25 32,-28 28,-33 20,-35 18,-32 15,-27 12,-17 13,-11 12,-5 9,-1 9,4 5,5 -4,5 -8,4 -13,8 -15,11','44,-25 47,-25 50,-15 49,-12 44,-17',
   '26,40 36,36 35,32 34,28 39,21 43,13 45,13 52,16 57,19 59,23 56,26 51,24 48,29 50,30 56,27 61,25 67,24 70,21 73,16 77,8 80,13 80,16 87,21 92,22 94,18 98,16 98,8 100,4 104,1 103,8 100,13 105,9 109,12 108,17 106,20 110,21 117,23 122,30 121,33 119,38 122,41 127,40 129,35 130,43 140,48 141,53 135,55 140,60 155,60 162,58 160,62 170,64 180,66 180,72 150,72 140,73 110,77 100,79 80,73 70,73 60,69 60,55 50,46 40,46 36,45 29,41',
   '130,31 132,34 135,34 140,35 141,38 142,43 145,44 141,45 139,40 136,37 132,35','80,6 82,7 81,9 80,9','95,5 98,4 106,-6 104,-5 100,-1','109,1 115,5 119,5 118,1 116,-4 111,-3','105,-6 114,-7 114,-8 106,-7','131,-1 141,-2 150,-10 141,-9 137,-5','120,18 122,18 124,12 126,7 122,7 120,12',
   '114,-22 114,-34 118,-35 124,-34 131,-31 138,-35 141,-38 147,-38 150,-37 153,-31 153,-25 146,-19 142,-11 136,-12 136,-15 130,-12 126,-14 122,-17','172,-34 175,-37 178,-38 176,-42 172,-45 167,-46 171,-41'].map(ring=>ring.split(' ').map(pt=>pt.split(',').map(Number)));
  let landDots='';
  function land(){
   if(landDots)return landDots;
   const inside=(lon,lat,poly)=>{let hit=false;for(let i=0,j=poly.length-1;i<poly.length;j=i++){const [xi,yi]=poly[i],[xj,yj]=poly[j];if((yi>lat)!==(yj>lat)&&lon<(xj-xi)*(lat-yi)/(yj-yi)+xi)hit=!hit;}return hit;};
   const dots=[];for(let y=4;y<VIEW.H;y+=9)for(let x=4;x<VIEW.W;x+=9){const lon=x/VIEW.W*360-180,lat=VIEW.top-y/VIEW.H*(VIEW.top-VIEW.bottom);if(LAND.some(poly=>inside(lon,lat,poly)))dots.push(`M${x} ${y}h0`);}
   return landDots=`<path class="sd-land" d="${dots.join('')}"/>`;
  }
  const ZOOMS={all:[0,0,1000,470],AS:[560,40,420,300],EU:[440,20,200,150],AF:[420,150,260,280],NA:[40,20,380,250],SA:[230,220,220,250],OC:[760,230,240,200]};
  function atlas(ix){
   const counts=new Map();for(const p of selection(ix,['iso','region','city']))if(p.iso)counts.set(p.iso,(counts.get(p.iso)||0)+1);
   const current=adapter.current?.(),here=current?profile(current).iso:'';
   const rows=[...counts].map(([iso,n])=>({c:D.countryByIso(iso),n})).filter(r=>r.c).sort((a,b)=>b.n-a.n);
   const max=rows[0]?.n||1,view=ZOOMS[state.zoom||'all'],scale=view[2]/1000;
   const lines=[];for(let lon=-150;lon<=180;lon+=30){const [x]=project(0,lon);lines.push(`<line x1="${x}" y1="0" x2="${x}" y2="${VIEW.H}"/>`);}for(let lat=60;lat>=-40;lat-=20){const [,y]=project(lat,0);lines.push(`<line x1="0" y1="${y}" x2="${VIEW.W}" y2="${y}"/>`);}
   // Larger countries first; a label is drawn only where it does not collide.
   const placed=[],mapWidth=canvas?.querySelector('.sd-stage')?.clientWidth||Math.max(260,(canvas?.clientWidth||1000)-36),font=14/Math.min(mapWidth/view[2],(window.innerWidth<=720?200:300)/view[3]),inView=(x,y)=>x>=view[0]&&x<=view[0]+view[2]&&y>=view[1]&&y<=view[1]+view[3];
   const dots=rows.map(({c,n})=>{const [x,y]=project(c.lat,c.lon),r=(3+Math.sqrt(n/max)*26)*Math.max(.45,scale);const on=state.iso===c.iso,live=here===c.iso;
    let label='';const w=(c.name.length+3)*font*.56,box=[x-w/2,y-r-4-font,x+w/2,y-r-4];
    if((on||placed.length<(state.zoom?26:16))&&inView(x,y)&&!placed.some(b=>box[0]<b[2]&&box[2]>b[0]&&box[1]<b[3]&&box[3]>b[1])){placed.push(box);label=`<text y="${(-r-4).toFixed(1)}" style="font-size:${font.toFixed(1)}px">${D.flag(c.iso)} ${esc(c.name)}</text>`;}
    return `<g class="sd-node${on?' is-on':''}${live?' is-live':''}" data-iso="${c.iso}" role="button" tabindex="0" aria-label="${esc(c.name)}, ${n.toLocaleString()} ${n===1?noun:nouns}" transform="translate(${x.toFixed(1)} ${y.toFixed(1)})"><circle r="${r.toFixed(1)}"/>${live?`<circle class="sd-pulse" r="${(r+4).toFixed(1)}"/>`:''}${label}</g>`;}).join('');
   return `<div class="sd-atlas"><svg viewBox="${view.join(' ')}" role="group" aria-label="${esc(nouns)} by country"><g class="sd-grid">${lines.join('')}</g>${land()}${dots}</svg><p class="sd-legend">${rows.length} ${rows.length===1?'country':'countries'} · bubble size = loaded ${nouns}${state.lang?' in '+esc(D.nativeName(state.lang)):''}</p></div>`;
  }
  function voices(ix){
   const m=new Map();for(const p of selection(ix,['lang']))for(const l of p.langs)m.set(l,(m.get(l)||0)+1);
   const langs=[...m].sort((a,b)=>languageOrder(a[0],b[0])||b[1]-a[1]);
   const current=adapter.current?.(),mine=current?profile(current).langs:[];
   const tiles=langs.slice(0,30).map(([l,n],i)=>`<button type="button" class="sd-voice${i<3?' is-xl':i<9?' is-l':''}${state.lang===l?' is-on':''}${mine.includes(l)?' is-live':''}" data-lang="${esc(l)}" aria-pressed="${state.lang===l}"><span class="sd-script${[...D.nativeName(l)].length>8?' is-long':''}" lang="${esc(l.slice(0,2))}">${esc(D.nativeName(l))}</span><span class="sd-voice-meta">${esc(D.title(l))} · ${n.toLocaleString()}</span></button>`).join('');
   const near=state.lang?languageNeighbours(state.lang,ix).filter(l=>m.has(l)):[];
   return `<div class="sd-voices">${tiles||'<p class="sd-empty">No languages here yet.</p>'}</div>${near.length?`<div class="sd-bridge"><span>Neighbouring voices</span>${near.map(l=>`<button type="button" data-lang="${esc(l)}">${esc(D.nativeName(l))}<small>${esc(D.title(l))}</small></button>`).join('')}</div>`:''}`;
  }
  function orbit(ix){
   const selected=selection(ix),candidate=orbitAnchor||adapter.current?.();
   const anchorRaw=selected.find(p=>p.raw===candidate)?.raw||selected[0]?.raw;if(!anchorRaw)return '<p class="sd-empty">No matches in this location and language.</p>';
   const anchor=profile(anchorRaw);orbitShown=anchor.key;const pool=selected.slice(0,2500);
   const ring=related(anchorRaw,{limit:24,pool,lambda:.6});
   const rings=[ring.slice(0,6),ring.slice(6,14),ring.slice(14,24)],R=[118,200,280],size=640,cx=size/2;
   const node=(r,i,n,radius,k)=>{const a=-Math.PI/2+i*2*Math.PI/n+(k*.35),x=cx+Math.cos(a)*radius,y=cx+Math.sin(a)*radius,s=[30,24,19][k];const p=profile(r.item);
    return `<g class="sd-orb" role="button" tabindex="0" data-key="${esc(r.key)}" data-reason="${esc(r.reason)}" aria-label="${esc(p.title)}: ${esc(r.reason)}" transform="translate(${x.toFixed(1)} ${y.toFixed(1)})"><circle r="${s+3}" class="sd-orb-ring"/><image href="${esc(art(r.item))}" x="${-s}" y="${-s}" width="${s*2}" height="${s*2}" clip-path="url(#${uid}-c${k})" preserveAspectRatio="xMidYMid slice"/></g>`;};
   const body=rings.map((list,k)=>list.map((r,i)=>node(r,i,list.length,R[k],k)).join('')).join('');
   return `<div class="sd-orbit"><svg viewBox="0 0 ${size} ${size}" role="group" aria-label="${esc(nouns)} similar to ${esc(anchor.title)}"><defs>${[30,24,19].map((s,k)=>`<clipPath id="${uid}-c${k}"><circle r="${s}"/></clipPath>`).join('')}<clipPath id="${uid}-core"><circle r="48"/></clipPath></defs>${R.map((r,k)=>`<circle class="sd-ring" cx="${cx}" cy="${cx}" r="${r}"/><text class="sd-ring-label" x="${cx}" y="${cx+r+15}">${['Closest','Similar','Further out'][k]}</text>`).join('')}<g class="sd-core" transform="translate(${cx} ${cx})"><circle r="52"/><image href="${esc(art(anchorRaw))}" x="-48" y="-48" width="96" height="96" clip-path="url(#${uid}-core)" preserveAspectRatio="xMidYMid slice"/></g>${body}</svg><div class="sd-orbit-caption" aria-live="polite"><strong>${esc(anchor.title)}</strong><span>Closer = more alike. Hover or focus a ${esc(noun)} to see why; select it to play and re-centre.</span></div></div>`;
  }
  function shelf(ix){
   const list=selection(ix);
   // The index already orders popularity. Never sort the entire catalogue on input.
   const ranked=list;
   const sounds=new Map();for(const p of list)for(const t of p.tags)if(t!==state.tag)sounds.set(t,(sounds.get(t)||0)+1);
   const soundChips=[...sounds].sort((a,b)=>b[1]-a[1]).slice(0,8).map(([t])=>`<button type="button" data-tag="${esc(t)}" aria-pressed="${state.tag===t}">${esc(D.title(t))}</button>`).join('');
   const groups=new Map();for(const p of ranked.slice(0,shelfLimit)){const category=D.title(p.tags[0]||(!['directory','telugu','tamil'].includes(p.facet)&&p.facet)||'Other '+nouns);if(!groups.has(category))groups.set(category,[]);groups.get(category).push(p);}
   const card=p=>{const cc=D.countryByIso(p.iso);return `<button type="button" class="sd-card" data-key="${esc(p.key)}"><img alt="" loading="lazy" decoding="async" src="${esc(art(p.raw))}"><strong>${esc(p.title)}</strong><small>${esc([cc&&D.flag(cc.iso)+' '+cc.name,p.langs[0]&&D.title(p.langs[0]),placeTitle(p.city||p.region)].filter(Boolean).join(' · '))}</small></button>`;};
   const cards=[...groups].map(([label,ps])=>`<section class="sd-category"><h3>${esc(label)}</h3><div class="sd-cards">${ps.map(card).join('')}</div></section>`).join('');
   const languages=new Map();for(const p of selection(ix,['lang','tag']))for(const l of p.langs)languages.set(l,(languages.get(l)||0)+1);
   const languageChips=[...languages].sort((a,b)=>languageOrder(a[0],b[0])||b[1]-a[1]).slice(0,12).map(([l,n])=>`<button type="button" data-lang="${esc(l)}" aria-pressed="${state.lang===l}">${esc(D.nativeName(l))}${D.nativeName(l)!==D.title(l)?' · '+esc(D.title(l)):''}<small>${n.toLocaleString()}</small></button>`).join('');
   return `<section class="sd-shelf" aria-label="${esc(D.title(nouns))} results"><div class="sd-shelf-head"><div><h3>${state.city?esc(placeTitle(state.city)):state.region?esc(placeTitle(state.region)):state.iso?esc(D.countryByIso(state.iso)?.name||''):state.zoom?CONTINENTS[state.zoom]:state.query?'Search results':'All '+esc(nouns)}</h3><p role="status">${list.length.toLocaleString()} ${list.length===1?esc(noun):esc(nouns)} · most popular first</p></div><button type="button" class="sd-play-all" data-play-all${ranked.length?'':' disabled'}>${svgIcon(ICON.play)}Play results</button></div>${languageChips?`<div class="sd-places sd-language-chips" aria-label="Languages in this location">${languageChips}</div>`:''}${soundChips?`<div class="sd-sounds" aria-label="Narrow by sound">${soundChips}</div>`:''}${state.lang||state.tag?`<button type="button" class="sd-more" data-reset-filters>Clear language and category filters</button>`:''}<div class="sd-categories">${cards||'<p class="sd-empty">No stations or channels match. Try a country name, another spelling or clear the filters.</p>'}</div>${ranked.length>shelfLimit?`<button type="button" class="sd-more" data-more>Show ${Math.min(36,ranked.length-shelfLimit)} more</button>`:''}</section>`;

  }
  let canvasKey='',canvasVisible=false,canvasAnchor='';
  function renderCanvas(){
   if(!canvas?.isConnected||searchPending||composing)return;const ix=build();canvasKey=ix.key;const current=adapter.current?.();canvasAnchor=current?adapter.key(current):'';
   const lenses=[['atlas','Atlas','Places'],['voices','Voices','Languages'],['orbit','Orbit','Similar picks']];
   if(!canvas.querySelector('[data-discovery-search]'))canvas.innerHTML=`<header class="sd-head"><div><h2>Discover</h2><p data-discovery-stats></p></div><div class="sd-lenses" role="tablist" aria-label="Explore by">${lenses.map(([k,label,sub])=>`<button type="button" role="tab" id="${uid}-${k}" aria-controls="${uid}-panel" data-lens="${k}">${svgIcon(ICON[k])}<span><strong>${label}</strong><small>${sub}</small></span></button>`).join('')}</div></header><div class="sd-search-bar"><label class="sd-search"><span>Search countries, states, cities or ${esc(nouns)}</span><input type="search" data-discovery-search autocomplete="off" placeholder="Try India, Japan or Hyderabad" maxlength="160"></label></div><div class="sd-toolbar"><button type="button" class="sd-more" data-toggle-map></button><button type="button" class="sd-more" data-reset-discovery>Reset discovery</button></div><p class="sd-search-status" data-search-status role="status" aria-live="polite"></p><div class="sd-content" data-discovery-content></div>`;
   canvas.querySelector('[data-discovery-stats]').textContent=ix.list.length.toLocaleString()+' '+nouns+' loaded · '+ix.byIso.size+(ix.byIso.size===1?' country':' countries')+' with stations';
   const input=canvas.querySelector('[data-discovery-search]');if(input.value!==state.query)input.value=state.query;
   for(const tab of canvas.querySelectorAll('[role=tab]')){const on=tab.dataset.lens===state.lens;tab.setAttribute('aria-selected',String(on));tab.tabIndex=on?0:-1;}
   // Search has a stable input node and renders only bounded results. The map
   // and similarity scoring are unnecessary while a text query is active.
   const hideMap=state.lens==='atlas'&&!mapOpen;const mapToggle=canvas.querySelector('[data-toggle-map]');mapToggle.hidden=state.lens!=='atlas';mapToggle.textContent=mapOpen?'Hide map':'Show map';mapToggle.setAttribute('aria-expanded',String(mapOpen));
   const stage=hideMap?'':state.lens==='voices'?voices(ix):state.lens==='orbit'?orbit(ix):atlas(ix);
   const content=canvas.querySelector('[data-discovery-content]'),scroll=content.querySelector('.sd-places')?.scrollTop||0;
   content.innerHTML=`<div class="sd-stage" id="${uid}-panel" role="tabpanel" aria-labelledby="${uid}-${state.lens}" data-lens="${state.lens}"${hideMap?' hidden':''}>${stage}</div>${geography(ix)}${countryNotice()}${shelf(ix)}`;
   if(content.querySelector('.sd-places'))content.querySelector('.sd-places').scrollTop=scroll;
   content.inert=false;content.removeAttribute('aria-busy');canvas.querySelector('[data-search-status]').textContent=state.query?'Matches for “'+state.query+'”':'';
  }
  function selectedCountry(){return state.iso||D.country(state.query)?.iso||'';}
  function ensureCountry(){
   const iso=selectedCountry();if(!iso||!adapter.ensureCountry)return;
   if(countryRequest?.iso===iso&&countryRequest.status==='loading')return;
   const token=++countryToken;countryRequest={iso,status:'loading'};renderCanvas();
   Promise.resolve().then(()=>adapter.ensureCountry(iso)).then(result=>{
    if(token!==countryToken||selectedCountry()!==iso)return;
    countryRequest={iso,status:result?.status||'error'};if(['loaded','partial'].includes(countryRequest.status))catalogueChanged();else renderCanvas();
   },()=>{if(token===countryToken){countryRequest={iso,status:'error'};renderCanvas();}});
  }
  function countryNotice(){
   if(!countryRequest||selectedCountry()!==countryRequest.iso)return '';
   const name=esc(D.countryByIso(countryRequest.iso)?.name||countryRequest.iso),status=countryRequest.status;
   if(status==='loading')return `<p class="sd-country-status" role="status">Loading ${name} stations directly from the enabled world directory…</p>`;
   if(['error','cancelled'].includes(status))return `<div class="sd-country-status" role="status">The country directory could not finish loading. Your loaded stations remain available. <button type="button" class="sd-more" data-retry-country>Retry country</button></div>`;
   if(status==='disabled'&&!selection(build(),['lang','tag']).length)return '<p class="sd-country-status">Enable the world directory in Station sources to load this country.</p>';
   if(status==='empty')return `<p class="sd-country-status" role="status">The enabled world directory returned no working stations for ${name}.</p>`;
   return '';
  }
  function flushSearch(){clearTimeout(searchTimer);searchPending=false;renderCanvas();ensureCountry();}
  const playKey=(key,list)=>{const ix=build();const p=ix.list.find(x=>x.key===key);if(p)adapter.play(p.raw,(list||[p]).map(x=>x.raw));};
  function onCanvasClick(event){
   const t=event.target.closest('button,[role="button"]');if(!t||!canvas.contains(t))return;const ix=build();
   if(searchPending)flushSearch();
   if(t.dataset.lens){state.lens=t.dataset.lens;orbitAnchor=null;}
   else if(t.dataset.zoom){Object.assign(state,{zoom:t.dataset.zoom==='all'?'':t.dataset.zoom,iso:'',region:'',city:'',query:'',lang:'',tag:''});shelfLimit=36;placeLimit=24;}
   else if(t.dataset.iso){Object.assign(state,{iso:t.dataset.iso,zoom:D.countryByIso(t.dataset.iso)?.continent||'',region:'',city:'',query:'',lang:'',tag:''});shelfLimit=36;placeLimit=24;}
   else if(t.dataset.region){Object.assign(state,{region:t.dataset.region,city:'',query:'',lang:'',tag:''});shelfLimit=36;placeLimit=24;}
   else if(t.dataset.city){Object.assign(state,{city:t.dataset.city,query:'',lang:'',tag:''});shelfLimit=36;placeLimit=24;}
   else if(t.dataset.place){const level=t.dataset.place;Object.assign(state,{city:'',query:'',lang:'',tag:''});if(level!=='region')state.region='';if(['world','continent'].includes(level))state.iso='';if(level==='world')state.zoom='';shelfLimit=36;placeLimit=24;}
   else if(t.dataset.lang){state.lang=state.lang===t.dataset.lang?'':t.dataset.lang;shelfLimit=36;placeLimit=24;}
   else if(t.dataset.tag){state.tag=state.tag===t.dataset.tag?'':t.dataset.tag;shelfLimit=36;placeLimit=24;}
   else if(t.dataset.clear){const k=t.dataset.clear;state[k]='';if(['zoom','iso'].includes(k)){state.region='';state.city='';if(k==='zoom')state.iso='';}shelfLimit=36;}
   else if('morePlaces' in t.dataset){placeLimit+=24;}
   else if('resetFilters' in t.dataset){state.lang='';state.tag='';shelfLimit=36;}
   else if('retryCountry' in t.dataset){ensureCountry();return;}
   else if('toggleMap' in t.dataset){mapOpen=!mapOpen;}
   else if('resetDiscovery' in t.dataset){mapOpen=true;Object.assign(state,{zoom:'',iso:'',region:'',city:'',lang:'',tag:'',query:''});placeLimit=24;shelfLimit=36;}
   else if('more' in t.dataset){shelfLimit+=36;}
   else if('playAll' in t.dataset){const list=[...canvas.querySelectorAll('.sd-card')].map(c=>c.dataset.key);const set=new Set(list);const ps=ix.list.filter(p=>set.has(p.key)).sort((a,b)=>list.indexOf(a.key)-list.indexOf(b.key));if(ps[0])adapter.play(ps[0].raw,ps.map(p=>p.raw));return;}
   else if(t.classList.contains('sd-card')){const keys=[...canvas.querySelectorAll('.sd-card')].map(c=>c.dataset.key);const set=new Set(keys);playKey(t.dataset.key,ix.list.filter(p=>set.has(p.key)).sort((a,b)=>keys.indexOf(a.key)-keys.indexOf(b.key)));return;}
   else if(t.classList.contains('sd-orb')){const p=ix.list.find(x=>x.key===t.dataset.key);if(p){orbitAnchor=p.raw;adapter.play(p.raw,[p.raw,...related(p.raw,{limit:24,pool:selection(ix)}).map(r=>r.item)]);}}
   else return;
   renderCanvas();if(t.dataset.iso)ensureCountry();
   if(t.dataset.iso||t.dataset.zoom||t.dataset.region||t.dataset.city){const heading=canvas.querySelector('.sd-place-heading h3');heading.tabIndex=-1;heading.focus({preventScroll:true});}
  }
  function onCanvasHover(event){
   const orb=event.target.closest?.('.sd-orb');const cap=canvas.querySelector('.sd-orbit-caption');if(!orb||!cap)return;
   const p=build().list.find(x=>x.key===orb.dataset.key);if(p)cap.innerHTML=`<strong>${esc(p.title)}</strong><span>${esc(orb.dataset.reason)}</span>`;
  }
  function mountCanvas(el){
   canvas=el;el.classList.add('sd-canvas');el.setAttribute('aria-label','Explore '+nouns);
   const search=event=>{if(event.target.matches('[data-discovery-search]')){state.query=event.target.value.slice(0,160);mapOpen=false;Object.assign(state,{zoom:'',iso:'',region:'',city:'',lang:'',tag:''});shelfLimit=36;placeLimit=24;selections.clear();clearTimeout(searchTimer);searchPending=true;const content=canvas.querySelector('[data-discovery-content]');content.inert=true;content.setAttribute('aria-busy','true');canvas.querySelector('[data-search-status]').textContent='Searching…';searchTimer=setTimeout(flushSearch,90);}};
   el.addEventListener('compositionstart',()=>{composing=true;clearTimeout(searchTimer);});el.addEventListener('input',event=>{if(!event.isComposing&&!composing)search(event);});el.addEventListener('compositionend',event=>{composing=false;search(event);});
   el.addEventListener('click',onCanvasClick);el.addEventListener('pointerover',onCanvasHover);el.addEventListener('focusin',onCanvasHover);
   el.addEventListener('keydown',event=>{if(event.target.matches('[role=tab]')&&['ArrowLeft','ArrowRight','Home','End'].includes(event.key)){event.preventDefault();const tabs=[...el.querySelectorAll('[role=tab]')],at=tabs.indexOf(event.target),next=event.key==='Home'?0:event.key==='End'?tabs.length-1:(at+(event.key==='ArrowRight'?1:-1)+tabs.length)%tabs.length;tabs[next].click();el.querySelector('[role=tab][aria-selected=true]')?.focus({preventScroll:true});return;}if((event.key==='Enter'||event.key===' ')&&event.target.matches('[role="button"]')){event.preventDefault();event.target.click();}});
   // Draw only while on screen; the catalogue keeps streaming in meanwhile.
   if('IntersectionObserver' in window)new IntersectionObserver(entries=>{canvasVisible=entries.some(e=>e.isIntersecting);if(canvasVisible&&(canvasKey!==indexKey||!canvas.innerHTML||canvasKey!==build().key))renderCanvas();},{rootMargin:'200px'}).observe(el);
   else{canvasVisible=true;idle(renderCanvas);}
  }

  // ── Queue rail ─────────────────────────────────────────────────────────────
  let rail=null,railSections=[],railKey='',railInputs='';
  function renderQueue(){
   if(!rail?.isConnected)return;const anchor=adapter.current?.()||null;const ix=build(),inputs=ix.key+'|'+(anchor?adapter.key(anchor):'')+'|'+(adapter.recent?.()||[]).slice(0,30).map(adapter.key).join(',')+'|'+(adapter.liked?.()||[]).map(adapter.key).join(',')+'|'+seed;if(inputs===railInputs)return;railInputs=inputs;railSections=queue(anchor);railKey=indexKey;
   const row=r=>{const p=profile(r.item);return `<button type="button" class="sd-row" data-key="${esc(r.key)}"><img alt="" loading="lazy" decoding="async" src="${esc(art(r.item))}"><span><strong>${esc(p.title)}</strong><small>${esc(r.reason)}</small></span></button>`;};
   rail.innerHTML=railSections.length?railSections.map(s=>`<section class="sd-qsec" data-section="${s.id}"><header><h3>${esc(s.title)}</h3>${s.hint?`<small>${esc(s.hint)}</small>`:''}</header>${s.items.map(row).join('')}</section>`).join('')+`<button type="button" class="sd-reshuffle" data-reshuffle>${svgIcon(ICON.shuffle)}Fresh picks</button>`:`<p class="sd-empty">Play a ${esc(noun)} to build a queue of related picks.</p>`;
  }
  function mountQueue(el){
   rail=el;el.classList.add('sd-queue');
   el.addEventListener('click',event=>{const t=event.target.closest('button');if(!t)return;
    if('reshuffle' in t.dataset){seed++;renderQueue();return;}
    const section=railSections.find(s=>s.items.some(r=>r.key===t.dataset.key));if(!section)return;
    const r=section.items.find(x=>x.key===t.dataset.key);adapter.play(r.item,section.items.map(x=>x.item));});
   idle(renderQueue);
  }
  /** Items to play after `raw` when nothing else defines the queue. */
  const nextFor=raw=>queue(raw).flatMap(s=>s.items.map(r=>r.item));
  let pending=0;
  function refresh(){if(pending)return;pending=requestAnimationFrame(()=>{pending=0;renderQueue();const current=adapter.current?.();
   // Orbit follows whatever is playing; a selection made inside Orbit already re-centred it.
   if(state.lens==='orbit'&&current&&adapter.key(current)!==canvasAnchor){orbitAnchor=null;if(canvasVisible)renderCanvas();}
   else if(canvasVisible&&(canvasKey!==indexKey||canvasAnchor!==(current?adapter.key(current):'')))renderCanvas();});}
  let catalogPending=false;
  function catalogueChanged(){if(catalogPending)return;catalogPending=true;idle(()=>{catalogPending=false;catalogRevision++;index=null;selections.clear();const key=build().key;if(railKey!==key)renderQueue();if(canvasVisible&&canvasKey!==key)renderCanvas();});}
  return {related,queue,nextFor,mountCanvas,mountQueue,refresh,catalogueChanged,renderCanvas,state:()=>({...state})};
 }
 window.SterlingDiscovery={create};
})();
