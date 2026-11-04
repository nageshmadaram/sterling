/* TV adapter for media/discovery.js: smart Up next in the right rail's
   "Suggested" mode and the Explore canvas under the player. Playback, sources
   and stream health stay in tv.html; this only reads channels and calls
   playQueuedChannel. No polling. */
(()=>{
 if(!window.SterlingDiscovery||typeof playStream!=='function')return;
 // iptv-org ids end in a country code: "ABPNews.in@SD" -> "in".
 const countryOf=ch=>{const m=String(ch.channelId||'').match(/\.([a-z]{2})(?:@|$)/i);return m?m[1].toLowerCase():ch.isIndian?'in':'';};
 const discovery=window.SterlingDiscovery.create({kind:'tv',noun:'channel',nouns:'channels',
  items:()=>allChannels.filter(isChannelVisible),key:ch=>ch.url,title:ch=>ch.name,art:ch=>getChannelPoster(ch),
  country:countryOf,languages:ch=>[ch.lang],tags:ch=>[ch.group].filter(Boolean),pop:ch=>(ch.verified?50:0)+(+ch.plays||0),facet:ch=>ch.group||'',
  current:()=>activeChannel,recent:()=>recentHistory,liked:()=>favorites,
  play:(ch,list)=>{playbackQueue=list&&list.length>1?list:[ch];playQueuedChannel(ch);}});
 window.tvDiscovery=discovery;

 // Suggested mode of the right rail becomes the sectioned, explained queue.
 const box=document.getElementById('up-next-container');
 const smart=document.createElement('div');smart.hidden=true;
 if(box){box.before(smart);discovery.mountQueue(smart);}
 const originalRail=renderUpNextQueue;
 renderUpNextQueue=function(...args){
  const on=Boolean(box)&&rightRailMode==='suggestions';smart.hidden=!on;if(box)box.hidden=on;
  if(on){const title=document.getElementById('right-rail-title');if(title)title.textContent='Up next · picked for this channel';
   const badge=document.getElementById('right-rail-total-badge');if(badge)badge.textContent='';discovery.refresh();return;}
  return originalRail.apply(this,args);
 };

 // Explore sits directly under the player and replaces dropdown browsing.
 const stage=document.getElementById('player-stage');
 if(stage){const explore=document.createElement('section');explore.id='tv-explore';explore.className='px-3 sm:px-4 lg:px-6';stage.after(explore);discovery.mountCanvas(explore);}

 const originalPlay=playStream;
 playStream=function(...args){const result=originalPlay.apply(this,args);discovery.refresh();return result;};
 const originalCatalog=rebuildCombinedChannelCatalog;
 rebuildCombinedChannelCatalog=function(...args){const result=originalCatalog.apply(this,args);discovery.catalogueChanged();return result;};
 if(rightRailMode==='suggestions')renderUpNextQueue(false);
})();
