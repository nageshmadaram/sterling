/* Library shell: Search, Recents and Your Library pages shared by Radio and TV.
   Each app passes an adapter; the shell owns layout only and never touches
   playback, storage or the network itself. */
(()=>{
 // Sterling Glyphs (CSS masks from /media/glyphs.css): 1em, currentColor.
 const ICON={spark:'sparkles',search:'search',back:'arrow-left',plus:'plus',add:'plus-circle',added:'check-circle',close:'close',
  sort:'sort',grid:'grid',list:'list',delisted:'delisted',pin:'pin',heart:'heart-filled',clock:'clock'};
 // Saved and pinned states carry the player accent; everything else follows the text colour.
 const ACCENT=new Set(['added','pin']);
 const getIcon=name=>{const glyph=ICON[name]||ICON.spark;return `<i class="sg sg-${glyph}${ACCENT.has(name)?' sps-green':''}" aria-hidden="true"></i>`;};
 // Sterling browse-tile colours: deep, readable under white text.
 const PALETTE=['#b4532a','#2b4c7e','#6a3fb5','#2f7d5b','#a8326e','#c2413b','#4d6f86','#5a4fcf','#9a6324','#3f7fbf','#8e3b8f','#2e7a72','#b83a4b','#7a5c9e','#2563a8','#c05621'];
 function el(tag,cls,text){const node=document.createElement(tag);if(cls)node.className=cls;if(text!=null)node.textContent=text;return node;}
 function iconButton(name,label,cls='sps-icon'){const b=el('button',cls);b.type='button';b.innerHTML=getIcon(name);b.setAttribute('aria-label',label);b.title=label;return b;}
 function art(src,cls='sps-art',fallback){const img=el('img',cls);img.alt='';img.loading='lazy';img.decoding='async';if(src)img.src=src;else if(fallback)img.src=fallback()||'';
  // A broken logo falls back to the generated station badge instead of leaving a hole.
  img.addEventListener('error',()=>{const next=fallback?.();if(next&&next!==img.src){img.src=next;fallback=null;}else img.style.visibility='hidden';});return img;}

 function mount(adapter){
  // The shared library must never fall back to radio labels for TV.
  const isTv=adapter.kind==='tv';
  const a={noun:isTv?'channels':'stations',itemType:isTv?'Channel':'Station',placeholder:'Search',libraryChips:[],...adapter};
  // Backward compatibility: the frontend can update before the protected
  // backend-served radio document is restarted.
  if(!a.openDelisted&&['radio','tv'].includes(a.kind)){
    a.delistedTitle=a.kind==='tv'?'Delisted Channels':'Delisted Stations';
    a.openDelisted=()=>window.SterlingStreamHealth?.open();
  }
  const count=n=>{n=Number(n)||0;return `${n.toLocaleString()} ${n===1?a.noun.replace(/s$/,''):a.noun}`;};
  const root=el('div','sps-root');root.hidden=true;root.dataset.kind=a.kind||'media';document.body.append(root);
  let page=null,focus=false,query='',chip='',sort='recents',grid=false,drill=null,timer=0,lastResults='';
  const rowCache=new Map();
  const state=()=>({page,focus,query});

  function header(title){
   const bar=el('header','sps-header');const avatar=el('button','sps-avatar',a.avatar?.()||'S');avatar.type='button';avatar.setAttribute('aria-label','Profile and settings');
   avatar.addEventListener('click',()=>a.openSettings?.());
   bar.append(avatar,el('h1','',title));
   if(a.openExtras){const extras=iconButton('spark','Extras: sleep timer, alarm, stats, backup','sps-icon sps-extras');extras.addEventListener('click',()=>a.openExtras());bar.append(extras);}
   return bar;
  }
  function row(item,{actions=true,removable=false}={}){
   const r=el('div','sps-row');r.setAttribute('role','button');r.tabIndex=0;r.dataset.id=item.id;
   const body=el('div','sps-row-body');body.append(el('strong','',item.title),el('small','',[item.type||a.itemType||'Station',item.subtitle].filter(Boolean).join(' • ')));
   r.append(art(item.art,'sps-art',a.fallbackArt?()=>a.fallbackArt(item.id):null),body);
   if(actions){const add=iconButton('add','','sps-row-action');
    // Update the icon in place: a full render would rebuild the list (and the search box) and flicker.
    const paint=()=>{const fav=Boolean(a.isFavorite?.(item.id));add.innerHTML=getIcon(fav?'added':'add');const label=fav?`Remove ${item.title} from your library`:`Add ${item.title} to your library`;add.setAttribute('aria-label',label);add.title=label;};
    r._paint=paint;paint();add.addEventListener('click',e=>{e.stopPropagation();a.toggleFavorite?.(item.id);paint();if(!(page==='search'&&focus))render();});r.append(add);}
   if(removable){const x=iconButton('close',`Remove ${item.title} from recents`,'sps-row-action');x.addEventListener('click',e=>{e.stopPropagation();a.removeRecent?.(item.id);if(page==='search'&&focus){r.remove();rowCache.delete('r:'+item.id);lastResults='';}else render();});r.append(x);}
   // The list this row sits in becomes the queue, in the order shown (Next continues after it).
   const play=()=>{const ids=[...(r.parentElement?.querySelectorAll(':scope>.sps-row[data-id]')||[])].map(n=>n.dataset.id);a.play(item.id,ids.length>1?ids:undefined);};r.addEventListener('click',play);r.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();play();}});
   return r;
  }

  function renderSearch(){
   if(focus){
    const top=el('div','sps-search-top');const back=iconButton('back','Back to search');back.addEventListener('click',()=>{focus=false;query='';render();});
    const input=el('input','sps-search-field');input.type='search';input.placeholder=a.placeholder;input.value=query;input.setAttribute('aria-label',a.placeholder);
    input.addEventListener('input',()=>{query=input.value;clearTimeout(timer);if(!query.trim())renderResults(list);else timer=setTimeout(()=>renderResults(list),70);});
    input.addEventListener('keydown',e=>{if(e.key==='Escape'){focus=false;query='';render();}if(e.key==='Enter'){const first=list.querySelector('.sps-row');first?.click();}});
    top.append(back,input);const list=el('div','sps-list');root.append(top,list);lastResults='';renderResults(list);
    requestAnimationFrame(()=>input.focus({preventScroll:true}));return;
   }
   root.append(header('Search'));
   const box=el('button','sps-search-box');box.type='button';box.innerHTML=getIcon('search');box.append(el('span','',a.placeholder));box.addEventListener('click',()=>{focus=true;render();});root.append(box);
   const tiles=el('div','sps-tiles');
   (a.categories?.()||[]).forEach((cat,i)=>{const t=el('button','sps-tile');t.type='button';t.style.background=cat.color||PALETTE[i%PALETTE.length];
    t.append(el('strong','',cat.label),el('small','',count(cat.count)));if(cat.art)t.append(art(cat.art,'sps-tile-art'));
    t.addEventListener('click',()=>{hide();a.openCategory?.(cat.key);});tiles.append(t);});
   root.append(tiles);
   const feature=a.featured?.()||[];
   if(feature.length){root.append(el('h2','sps-section',a.featuredTitle||'Discover something new'));const strip=el('div','sps-tall');
    for(const item of feature.slice(0,10)){const card=el('button','sps-tall-card');card.type='button';card.append(art(item.art),el('strong','',item.title));card.addEventListener('click',()=>a.play(item.id));strip.append(card);}root.append(strip);}
  }
  // Rows are reused by id, so typing only adds or removes rows; loaded artwork never reloads.
  function cachedRow(item,removable){
   const key=`${removable?'r':'s'}:${item.id}`;let node=rowCache.get(key);
   if(!node){node=row(item,{removable});rowCache.set(key,node);if(rowCache.size>400)rowCache.delete(rowCache.keys().next().value);}else node._paint?.();
   return node;
  }
  function find(q,limit){
   if(a.search)return a.search(q,limit);
   const out=[];for(const item of a.items()){if(`${item.title} ${item.subtitle||''}`.toLowerCase().includes(q)){out.push(item);if(out.length>=limit)break;}}return out;
  }
  function renderResults(list){
   if(!query.trim()){
    const recents=(a.recents?.()||[]).slice(0,30),signature='recents|'+recents.map(item=>item.id).join('|');
    if(signature===lastResults&&list.childElementCount)return;lastResults=signature;
    list.replaceChildren(el('h2','sps-section',recents.length?'Recents':'No recent searches'),...recents.map(item=>cachedRow(item,true)));root.scrollTop=0;return;
   }
   const q=query.trim().toLowerCase(),out=find(q,60),signature='q|'+out.map(item=>item.id).join('|');
   if(signature===lastResults&&list.childElementCount)return;lastResults=signature;
   if(!out.length){list.replaceChildren(el('p','sps-empty',`No ${a.noun} found for “${query.trim()}”.`));return;}
   list.replaceChildren(...out.map(item=>cachedRow(item,false)));root.scrollTop=0;
  }

  function libraryEntries(){
   const favs=a.favorites?.()||[],recents=a.recents?.()||[];
   const delisted=a.openDelisted?[{id:'__delisted',title:a.delistedTitle||'Delisted',subtitle:'Review and restore unavailable '+a.noun,tile:'delisted',pinned:true,onOpen:a.openDelisted}]:[];
   const pinned=[{id:'__liked',title:a.likedTitle||'Liked',subtitle:`Playlist • ${count(favs.length)}`,tile:'liked',pinned:true,items:favs},
    ...delisted,
    {id:'__recent',title:'Recently played',subtitle:`Updated ${recents.length?'today':'when you play'}`,tile:'recent',pinned:true,items:recents}];
   const groups=(a.categories?.()||[]).filter(c=>c.count>0).map(c=>({id:'cat:'+c.key,title:c.label,subtitle:`Playlist • ${count(c.count)}`,mosaic:c.mosaic||[c.art].filter(Boolean),category:c.key,chip:c.chip||'playlists'}));
   let entries=[...pinned,...groups.map(g=>({...g})),...favs.map(f=>({...f,subtitle:[f.type||a.itemType||'Station',f.subtitle].filter(Boolean).join(' • '),chip:'saved'}))];
   if(chip)entries=entries.filter(e=>e.pinned?chip==='playlists':e.chip===chip);
   if(sort==='alpha')entries=[...entries.filter(e=>e.pinned),...entries.filter(e=>!e.pinned).sort((x,y)=>x.title.localeCompare(y.title))];
   return entries;
  }
  function tile(entry){
   if(entry.tile==='liked'){const t=el('span','sps-art sps-art-liked');t.innerHTML=getIcon('heart');return t;}
   if(entry.tile==='recent'){const t=el('span','sps-art sps-art-recent');t.innerHTML=getIcon('clock');return t;}
   if(entry.tile==='delisted'){const t=el('span','sps-art sps-art-delisted');t.innerHTML=getIcon('delisted');return t;}
   if(entry.mosaic&&entry.mosaic.length>1){const m=el('span','sps-art sps-mosaic');for(const src of entry.mosaic.slice(0,4))m.append(art(src,''));return m;}
   return art(entry.mosaic?.[0]||entry.art);
  }
  function renderLibrary(){
   if(drill){
    const top=el('div','sps-search-top');const back=iconButton('back','Back to your library');back.addEventListener('click',()=>{drill=null;render();});
    top.append(back,el('h1','sps-drill-title',drill.title));root.append(top);const list=el('div','sps-list');
    const items=drill.items||[];if(!items.length)list.append(el('p','sps-empty',drill.id==='__liked'?`Tap ⊕ on any ${a.itemType?.toLowerCase()||'station'} to save it here.`:'Nothing played yet.'));
    for(const item of items)list.append(row(item,{removable:drill.id==='__recent'}));root.append(list);return;
   }
   const head=header('Your Library');const tools=el('div','sps-header-tools');const find=iconButton('search','Search your library');find.addEventListener('click',()=>{page='search';focus=true;render();});
   const plus=iconButton('plus',a.createLabel||'Add a source');plus.addEventListener('click',()=>a.create?.());tools.append(find,plus);head.append(tools);root.append(head);
   const chips=el('div','sps-chips');for(const c of a.libraryChips){const b=el('button','sps-chip',c.label);b.type='button';b.setAttribute('aria-pressed',String(chip===c.key));b.addEventListener('click',()=>{chip=chip===c.key?'':c.key;render();});chips.append(b);}root.append(chips);
   const bar=el('div','sps-sortbar');const s=el('button','sps-sort');s.type='button';s.innerHTML=getIcon('sort');s.append(el('span','',sort==='recents'?'Recents':'Alphabetical'));s.addEventListener('click',()=>{sort=sort==='recents'?'alpha':'recents';render();});
   const g=iconButton(grid?'list':'grid',grid?'Show as list':'Show as grid');g.addEventListener('click',()=>{grid=!grid;render();});bar.append(s,g);root.append(bar);
   const list=el('div',grid?'sps-grid':'sps-list');
   for(const entry of libraryEntries()){
    const r=el('div','sps-row sps-lib-row');r.setAttribute('role','button');r.tabIndex=0;const body=el('div','sps-row-body');const title=el('strong',entry.id==='__liked'?'sps-green':'',entry.title);const sub=el('small','');
    if(entry.pinned){const p=el('span','sps-pin');p.innerHTML=getIcon('pin');sub.append(p);}sub.append(document.createTextNode(entry.subtitle||''));body.append(title,sub);r.append(tile(entry),body);
    const open=()=>{if(entry.onOpen){entry.onOpen();}else if(entry.items){drill=entry;render();}else if(entry.category){hide();a.openCategory?.(entry.category);}else a.play(entry.id);};
    r.addEventListener('click',open);r.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();open();}});list.append(r);
   }
   root.append(list);
  }
  function render(){
   root.replaceChildren();root.scrollTop=0;
   if(!page){root.hidden=true;document.documentElement.classList.remove('sps-open');return;}
   root.hidden=false;document.documentElement.classList.add('sps-open');root.dataset.page=page;
   if(page==='search')renderSearch();else renderLibrary();
  }
  function show(next,opts={}){page=next;focus=Boolean(opts.focus);drill=null;if(next==='library'&&opts.collection==='__liked'){drill={id:'__liked',title:a.likedTitle||'Liked',items:a.favorites?.()||[]};}render();a.onShow?.(next);}
  function hide(){if(!page)return;page=null;focus=false;query='';drill=null;render();a.onShow?.(null);}
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&page&&!focus)hide();});
  return Object.freeze({show,hide,refresh:()=>{if(page&&!(page==='search'&&focus))render();},state});
 }
 /** Dominant colour of an image, darkened for a Now Playing backdrop. Null when unreadable. */
 function tint(img){
  try{
   if(!img||!img.complete||!img.naturalWidth)return null;
   const c=document.createElement('canvas');c.width=c.height=16;const g=c.getContext('2d',{willReadFrequently:true});g.drawImage(img,0,0,16,16);
   const d=g.getImageData(0,0,16,16).data;let r=0,gr=0,b=0,w=0;
   for(let i=0;i<d.length;i+=4){const mx=Math.max(d[i],d[i+1],d[i+2]),mn=Math.min(d[i],d[i+1],d[i+2]);const sat=mx-mn+8;r+=d[i]*sat;gr+=d[i+1]*sat;b+=d[i+2]*sat;w+=sat;}
   if(!w)return null;const k=0.78;return `rgb(${Math.round(r/w*k)},${Math.round(gr/w*k)},${Math.round(b/w*k)})`;
  }catch{return null;}
 }
 /** Paint a now-playing sheet (and optional mini player) from its artwork image. */
 function bindTint(img,targets){
  const apply=()=>{const col=tint(img);for(const [el,kind] of targets){if(!el)continue;
   if(!col){el.style.removeProperty('--sps-artwork-backdrop');continue;}
   // Artwork supplies a dark-theme accent, not an inline !important override
   // of the host's light palette. CSS applies it only in the dark scheme.
   el.style.setProperty('--sps-artwork-backdrop',kind==='mini'?col:`linear-gradient(180deg,${col} 0%,${col} 22%,#121212 82%)`);}};
  img.addEventListener('load',apply);if(img.complete)apply();
 }
 // Pull down at the top of a scrolling page to refresh, like a native app. The page scrolls inside its
 // own element, so the browser's built-in pull-to-refresh never fires there.
 function pullToRefresh(scroller,onRefresh,threshold=64){
  if(!scroller||scroller.dataset.spsPull)return;scroller.dataset.spsPull='1';
  const ring=el('div','sps-pull');ring.setAttribute('aria-hidden','true');ring.append(el('span'));document.body.append(ring);
  let start=null,pull=0,busy=false;
  const place=(y,animate)=>{ring.classList.toggle('sps-pull-animate',animate);ring.style.setProperty('--sps-pull',`${y}px`);ring.style.opacity=y>4?String(Math.min(1,y/threshold)):'0';};
  scroller.addEventListener('touchstart',e=>{start=!busy&&scroller.scrollTop<=0&&e.touches.length===1?e.touches[0].clientY:null;pull=0;},{passive:true});
  scroller.addEventListener('touchmove',e=>{if(start===null)return;const d=e.touches[0].clientY-start;if(d<=0||scroller.scrollTop>0){place(0,false);pull=0;return;}pull=Math.min(d*.5,threshold*1.4);place(pull,false);ring.classList.toggle('sps-pull-ready',pull>=threshold);},{passive:true});
  scroller.addEventListener('touchend',async()=>{if(start===null)return;start=null;
   if(pull<threshold){place(0,true);return;}
   busy=true;ring.classList.add('sps-pull-busy');place(threshold,true);
   try{await Promise.all([Promise.resolve(onRefresh()),new Promise(r=>setTimeout(r,700))]);}catch(_){}
   ring.classList.remove('sps-pull-busy','sps-pull-ready');place(0,true);busy=false;});
 }
 window.SterlingLibraryShell=Object.freeze({mount,palette:PALETTE,tint,bindTint,pullToRefresh});
})();
