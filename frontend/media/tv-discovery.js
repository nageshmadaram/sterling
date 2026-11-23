/* TV adapter for media/discovery.js: smart Up next in the right rail's
   "Suggested" mode and the Explore canvas under the player. Playback, sources
   and stream health stay in tv.html; this only reads channels and calls
   playQueuedChannel. No polling. */
(()=>{
 if(!window.SterlingDiscovery||typeof playStream!=='function')return;
 // iptv-org ids end in a country code: "ABPNews.in@SD" -> "in".
 const countryOf=ch=>{if(ch.country||ch.countrycode)return ch.country||ch.countrycode;const m=String(ch.channelId||'').match(/\.([a-z]{2})(?:@|$)/i);return m?m[1].toLowerCase():ch.isIndian?'in':'';};
 const discovery=window.SterlingDiscovery.create({kind:'tv',noun:'channel',nouns:'channels',
  items:()=>allChannels.filter(isChannelVisible),key:ch=>ch.url,title:ch=>ch.name,art:ch=>getChannelPoster(ch),
  country:countryOf,region:ch=>ch.region||ch.state,city:ch=>ch.city,languages:ch=>[ch.lang],tags:ch=>[ch.group].filter(Boolean),pop:ch=>(ch.verified?50:0)+(+ch.plays||0),facet:ch=>ch.group||'',
  current:()=>activeChannel,recent:()=>recentHistory,liked:()=>favorites,
  play:(ch,list)=>{playbackQueue=list&&list.length>1?list:[ch];playQueuedChannel(ch);document.querySelector('[data-discovery-route="home"]')?.click();document.getElementById('main-scroll')?.scrollTo({top:0,behavior:'smooth'});}});
 window.tvDiscovery=discovery;

 // Suggested mode of the right rail becomes the sectioned, explained queue.
 const box=document.getElementById('up-next-container');
 const smart=document.createElement('div');smart.id='tv-suggested-panel';smart.hidden=true;smart.setAttribute('role','tabpanel');smart.setAttribute('aria-labelledby','rchip-suggestions');smart.setAttribute('aria-label','Suggested channels');smart.setAttribute('aria-live','polite');
 if(box){box.before(smart);discovery.mountQueue(smart);}
 const originalRail=renderUpNextQueue;
 renderUpNextQueue=function(...args){
  const on=Boolean(box)&&rightRailMode==='suggestions';smart.hidden=!on;if(box)box.hidden=on;
  if(on){const title=document.getElementById('right-rail-title');if(title)title.textContent='Up next · picked for this channel';
   const badge=document.getElementById('right-rail-total-badge');if(badge)badge.textContent='';discovery.refresh();return;}
  return originalRail.apply(this,args);
 };

 // All / Telugu / Explore share the same section navigation on each layout.
 const stage=document.getElementById('player-stage');
 if(stage){
  const explore=document.createElement('section');explore.id='tv-explore';stage.after(explore);discovery.mountCanvas(explore);
  const desktop=document.createElement('nav');desktop.className='sd-discovery-nav';desktop.setAttribute('aria-label','TV sections');
  desktop.innerHTML='<button type="button" data-discovery-route="home">All</button><button type="button" data-discovery-route="telugu">Telugu</button><button type="button" data-discovery-open>Explore</button>';stage.before(desktop);
  const tabs=document.querySelector('#tv-mobile-shell .tm-tabs');
  if(tabs){const button=document.createElement('button');button.type='button';button.dataset.discoveryOpen='';button.textContent='Explore';tabs.querySelector('[data-tm-action=telugu]')?.after(button);}
  let marker='';
  const close=()=>{document.body.removeAttribute('data-discovery-section');for(const b of document.querySelectorAll('[data-discovery-open]'))b.setAttribute('aria-pressed','false');};
  const openExplore=()=>{if(document.body.classList.contains('tm-now-open'))document.querySelector('#tv-now-playing [data-tm-action=collapse]')?.click();document.body.classList.remove('tm-search-active');document.querySelector('#tv-mobile-shell [data-tm-action=home]')?.click();marker=document.body.dataset.mediaView;document.body.dataset.discoverySection='true';for(const b of document.querySelectorAll('[data-discovery-open]'))b.setAttribute('aria-pressed','true');discovery.renderCanvas();explore.scrollIntoView({block:'start'});requestAnimationFrame(()=>discovery.renderCanvas());};
  addEventListener('message',event=>{if(event.source===parent&&event.data?.type==='sterling.tv.command'&&event.data.action==='explore')openExplore();});
  // Contextual Space links delegate to the protected TV app's existing
  // catalogue, library and programme-guide navigation controllers.
  addEventListener('message',event=>{
   if(event.source!==parent||event.data?.type!=='sterling.tv.command'||event.data.action!=='section')return;
   const destination=event.data.value;
   if(!['channels','search','liked','guide'].includes(destination))return;
   // Never leave a previously open TV sheet or full-screen Now Playing view
   // blocking the destination selected from Sterling's outer navigation.
   if(typeof closeSheet==='function')closeSheet();
   if(isMobile()&&expanded)setExpanded(false);
   if(destination==='guide'){
    close();
    // The guide is a sheet on phones and a right rail on desktop.
    // Selecting it must work even if EPG mode was previously selected.
    if(typeof tvShell!=='undefined')tvShell?.hide();
    if(isMobile()){
     showSheet('epg');
    }else{
     if(rightRailMode!=='epg')openRightRailEpg();
     const rail=document.getElementById('watch-up-next-rail');
     if(rail){rail.classList.remove('hidden');rail.classList.add('flex');rail.scrollIntoView({block:'nearest'});}
    }
    return;
   }
   close();
   if(typeof tvShell==='undefined'||!tvShell)return;
   if(destination==='channels'){tvShell.hide();run('live');}
   else if(destination==='search')tvShell.show('search',{focus:true});
   else if(destination==='liked')tvShell.show('library',{collection:'__liked'});
  });
  document.addEventListener('click',event=>{
   const target=event.target.closest('button');if(!target)return;
   if(target.matches('[data-discovery-open]')){
    openExplore();
   }else if(target.dataset.discoveryRoute){close();document.querySelector('#tv-mobile-shell [data-tm-action='+target.dataset.discoveryRoute+']')?.click();}
   else if(target.closest('.tm-tabs,.tm-context,#category-chips,#tv-mobile-nav')||target.matches('[data-tm-category],[data-tm-action=search]'))close();
  },true);
  new MutationObserver(()=>{if(document.body.dataset.discoverySection&&document.body.dataset.mediaView!==marker)close();for(const b of desktop.querySelectorAll('[data-discovery-route]'))b.setAttribute('aria-pressed',String(!document.body.dataset.discoverySection&&b.dataset.discoveryRoute===document.body.dataset.mediaView));}).observe(document.body,{attributes:true,attributeFilter:['data-media-view']});
 }
 // Keep Telugu first among concrete languages in both the toolbar and its
 // copied mobile filter sheet. "All" remains the reset choice.
 const controls=renderCatalogControls;renderCatalogControls=function(...args){
  const result=controls.apply(this,args),select=document.getElementById('catalog-lang-select');
  const telugu=select&&[...select.options].find(option=>option.value.toLowerCase()==='telugu');if(telugu&&select.options[0]!==telugu)select.options[0].after(telugu);
  return result;
 };

 const originalPlay=playStream;
 playStream=function(...args){const result=originalPlay.apply(this,args);discovery.refresh();return result;};
 const originalCatalog=rebuildCombinedChannelCatalog;
 rebuildCombinedChannelCatalog=function(...args){const result=originalCatalog.apply(this,args);discovery.catalogueChanged();return result;};
 if(rightRailMode==='suggestions')renderUpNextQueue(false);
})();
