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
  play:(ch,list)=>{playbackQueue=list&&list.length>1?list:[ch];playQueuedChannel(ch);if(document.body.dataset.discoverySection==='true')window.dispatchEvent(new CustomEvent('sterling-tv-section',{detail:'watch'}));document.getElementById('main-scroll')?.scrollTo({top:0,behavior:'auto'});}});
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
  desktop.innerHTML='<button type="button" data-discovery-route="home" aria-pressed="false">All channels</button><button type="button" data-discovery-route="telugu" aria-pressed="false">Telugu</button><button type="button" data-discovery-open aria-pressed="false">Explore</button>';document.getElementById('main-scroll').prepend(desktop);
  const tabs=document.querySelector('#tv-mobile-shell .tm-tabs');
  if(tabs){const button=document.createElement('button');button.type='button';button.dataset.discoveryOpen='';button.textContent='Explore';tabs.querySelector('[data-tm-action=telugu]')?.after(button);}
  const main=document.getElementById('main-scroll');
  const route=detail=>window.dispatchEvent(new CustomEvent('sterling-tv-section',{detail}));
  const isExplore=()=>document.body.dataset.discoverySection==='true';
  let selected='';
  const paint=()=>{
   for(const b of document.querySelectorAll('[data-discovery-open]'))b.setAttribute('aria-pressed',String(isExplore()));
   for(const b of desktop.querySelectorAll('[data-discovery-route]'))b.setAttribute('aria-pressed',String(!isExplore()&&b.dataset.discoveryRoute===selected));
  };
  const close=()=>{if(isExplore()){delete document.body.dataset.discoverySection;paint();}};
  window.addEventListener('sterling-tv-explore-close',close);
  const openExplore=()=>{
   if(!isExplore()){route('prepare-explore');selected='';document.body.dataset.discoverySection='true';}
   main.scrollTop=0;paint();discovery.renderCanvas();
   requestAnimationFrame(()=>{if(isExplore()){main.scrollTop=0;discovery.renderCanvas();paint();}});
  };
  addEventListener('message',event=>{if(event.source===parent&&event.data?.type==='sterling.tv.command'&&event.data.action==='explore')openExplore();});
  document.addEventListener('click',event=>{
   const target=event.target.closest('button');if(!target)return;
   if(target.matches('[data-discovery-open]')){
    event.preventDefault();openExplore();
   }else if(target.dataset.discoveryRoute){
    event.preventDefault();close();route(target.dataset.discoveryRoute==='home'?'all':'telugu');selected=target.dataset.discoveryRoute;paint();
   }else if(target.closest('.tm-tabs,.tm-context,#category-chips,#tv-mobile-nav')||target.matches('[data-tm-category],[data-tm-action=search]')){
    close();selected='';paint();
   }
  },true);
  new MutationObserver(()=>{if(!isExplore()&&document.body.dataset.mediaView!=='live')selected='';paint();}).observe(document.body,{attributes:true,attributeFilter:['data-media-view']});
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
