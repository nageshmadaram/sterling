/* Host-authenticated, database-backed catalogue checks. No bearer enters this frame. */
(()=>{
 let config,revision=0,manualRevision=0,sequence=0,pending=new Map(),review=new Map(),entries=new Map(),busy=false,lastSync=0,stats={total:0,due:0,interval_days:30},panel,attached=false;
  const recentReports=new Map();
  const delistedName=()=>config?.kind==='tv'?'Delisted channels':'Delisted stations';
 const request=(op,body)=>new Promise((resolve,reject)=>{
  if(parent===window)return reject(Error('Open this player in Sterling to use database checks.'));
  const requestId='health-'+(++sequence),timeout=op==='epg'?55000:25000,
    timer=setTimeout(()=>{pending.delete(requestId);reject(Error(op==='epg'?'Programme guide timed out. Retry the schedule.':'Stream checks are reconnecting. Try again.'));},timeout);
  pending.set(requestId,{resolve,reject,timer});parent.postMessage({type:'sterling.media.health',kind:config.kind,requestId,op,body},'*');
 });
 addEventListener('message',e=>{if(e.source!==parent||e.data?.type!=='sterling.media.health.result')return;const p=pending.get(e.data.requestId);if(!p)return;clearTimeout(p.timer);pending.delete(e.data.requestId);e.data.error?p.reject(Error(e.data.error)):p.resolve(e.data.result);});
 const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text)n.textContent=text;if(cls)n.className=cls;return n;};
 const key=station=>String(config.key(station));
 const norm=s=>String(s||'').toLowerCase().replace(/\b(?:\d{3,4}p|hd|live)\b/g,'').replace(/[^\p{L}\p{N}]/gu,'');
 // Programme guide: one cache shared by the inline guide, the EPG rail and the
 // guide sheet. Requests are de-duplicated and at most three run at once.
 const guides=new Map(),guideWaiters=new Map(),guideQueue=[];let guideActive=0;
 function pumpGuides(){
  while(guideActive<3&&guideQueue.length){
   const job=guideQueue.shift();guideActive++;
   request('epg',job.body).then(job.ok,job.fail).finally(()=>{guideActive--;pumpGuides();});
  }
 }
 function guideState(station){
  if(!config||config.kind!=='tv'||!station)return null;
  const k=key(station),hit=guides.get(k);
  if(hit&&hit.expires>Date.now())return hit.data;
  return guideWaiters.has(k)?{pending:true,items:[]}:null;
 }
 function loadGuide(station,force=false){
  if(!config||config.kind!=='tv'||!station)return Promise.resolve(null);
  const k=key(station),hit=guides.get(k);
  if(!force&&hit&&hit.expires>Date.now())return Promise.resolve(hit.data);
  if(guideWaiters.has(k))return guideWaiters.get(k);
  const body={channel_id:String(station.channelId||'').slice(0,160),name:String(config.name(station)||'').slice(0,160)};
  const waiter=new Promise((ok,fail)=>{guideQueue.push({body,ok,fail});pumpGuides();})
   .then(data=>data&&Array.isArray(data.items)?data:{items:[],message:'Programme service returned an invalid response.'},
     error=>({items:[],message:error?.message||'Programme guide unavailable.'}))
   .then(data=>{
    // A missing or failed schedule should never be cached as long as valid listings.
    guides.set(k,{data,expires:Date.now()+(data.items.length?300000:30000)});
    if(guides.size>400)guides.delete(guides.keys().next().value);
    guideWaiters.delete(k);
    dispatchEvent(new CustomEvent('sterling-programme-guide',{detail:{key:k}}));
    return data;
   });
  guideWaiters.set(k,waiter);
  return waiter;
 }
 async function catalogue(){
  const yieldUI=()=>new Promise(resolve=>setTimeout(resolve,0));
  const items=config.catalogue()||[],groups=new Map(),nextEntries=new Map();let processed=0;indexedNames.clear();
  for(const station of items){if(++processed%150===0)await yieldUI();const k=key(station);if(!k||k.length>2048)continue;const title=config.name(station)||'Untitled';const group=norm(title)+'|'+norm(config.context?.(station));let urls=groups.get(group);if(!urls){urls=new Set();groups.set(group,urls);}for(const url of config.sources(station)||[]){try{const u=new URL(url);if(['https:','http:'].includes(u.protocol)&&!u.username&&!u.password&&u.href.length<=4096)urls.add(u.href);}catch{}}nextEntries.set(k,{key:k,name:title.slice(0,240),group,station});
    if(config.kind==='tv'&&title){if(!indexedNames.has(title))indexedNames.set(title,station);else if(indexedNames.get(title)?.url!==station.url)indexedNames.set(title,false);}}
  const out=[];let digest=2166136261;
  processed=0;
  for(const entry of nextEntries.values()){if(++processed%150===0)await yieldUI();const sources=[...(groups.get(entry.group)||[])];if(!sources.length||sources.length>64)continue;const row={key:entry.key,name:entry.name,sources};out.push(row);for(const ch of row.key+row.name+sources.join('|'))digest=Math.imul(digest^ch.charCodeAt(0),16777619);}
  entries=nextEntries;
  if(guideRefresh)guideRefresh();
  return {stations:out,digest:'catalogue-v1:'+out.length+':'+(digest>>>0).toString(16)};
 }
 function acceptIfCurrent(result,version){if(version===manualRevision)accept(result);}
 function accept(result){const before=[...review.keys()].join('|');stats=result;review=new Map((result.review||[]).map(row=>[row.key,row]));if(before!==[...review.keys()].join('|')){revision++;config.changed?.();}aboutRefresh?.();radioRefresh?.();render();}
 async function synchronize(force=false){
  if(busy||!config||(!force&&Date.now()-lastSync<900000))return;busy=true;
  try{
   const initialRevision=manualRevision;
   const status=await request('list');acceptIfCurrent(status,initialRevision);
   if(!force && document.hidden)return;
   const data=await catalogue();
   if(status.digest!==data.digest){
    let batch=[],bytes=0;
    const flush=async()=>{if(!batch.length)return;await request('sync',{stations:batch,digest:data.digest});batch=[];bytes=0;await new Promise(resolve=>setTimeout(resolve,100));};
    for(const station of data.stations){const size=new TextEncoder().encode(JSON.stringify(station)).length;if(batch.length>=100||bytes+size>440000)await flush();batch.push(station);bytes+=size;}await flush();
    await request('sync',{stations:[],digest:data.digest,complete:true});
    const version=manualRevision;acceptIfCurrent(await request('list'),version);
   }
   lastSync=Date.now();note('Catalogue synchronized. Checks run in the background, one stream at a time.');
  }catch(error){note(error.message);}finally{busy=false;render();}
 }
 function note(text){const node=panel?.querySelector('[data-health-note]');if(node&&node.textContent!==text)node.textContent=text;}
 // A request can time out after SQLite commits. Read the authoritative state
 // before allowing a manual retry, so a confirmed Delist is not reported as a
 // failed save or submitted twice. Never assume success without a fresh GET.
 async function reconcileManual(k,expectedReview,error){
  if(!/reconnect|timed out|network|failed to fetch|HTTP 5[0-9][0-9]|service is busy/i.test(String(error?.message||'')))return false;
  try{
   const listing=await request('list');
   if(!Array.isArray(listing?.review))return false;
   if(listing.review.some(row=>row.key===k)!==expectedReview)return false;
   accept(listing);
   return true;
  }catch{return false;}
 }
 async function action(operation,key=null,interval_days=null){
    const manual=operation==='review'||operation==='restore';
    try{
      const entry=key?entries.get(key):null;
      const name=entry?.name||review.get(key)?.name||(config?.kind==='radio'?'Station':'Channel');
      const station=manual&&entry?.station?selectedStationPayload(entry.station,key,name):null;
      const previous=manual?review.has(key):false;
      const result=await request('action',{action:operation,key,interval_days,
        ...(manual?{compact:true,...(station?{station}:{})}:{})});
      if(manual)confirmManual(result,key,name,previous);
      else{
        accept(result);
        if(operation==='interval'&&stats.interval_days!==interval_days)throw Error('Automatic check interval was not saved.');
      }
      const shared=stats.shared_pool_version===1;
      const message=operation==='review'?name+(shared?' shared with Sterling Delisted.':' delisted locally; shared pool requires a backend update.'):operation==='restore'?name+(shared?' restored across Sterling.':' restored locally.'):operation==='refresh'?'Source checks queued. Playback is unaffected.':operation==='interval'?'Automatic check frequency saved.':'Channel status updated.';
      note(message);if(['review','restore','refresh','interval'].includes(operation))notify(message);
    }catch(error){
      if(manual&&key&&await reconcileManual(key,operation==='review',error)){
        const message='Delist change saved and verified after reconnecting.';
        note(message);notify(message);return;
      }
      note(error.message);notify(error.message,true);
    }
  }
 function render(){
    if(!panel?.open)return;
    panel.querySelector('[data-health-title]').textContent=delistedName();
    const mode=panel.querySelector('[data-health-mode][aria-selected=true]')?.dataset.healthMode||'delisted';
    const query=panel.querySelector('[data-health-search]').value.trim().toLowerCase();
    const all=mode==='delisted'?[...review.values()]:[...entries.values()].filter(item=>!review.has(item.key));
    const filtered=all.filter(item=>item.name.toLowerCase().includes(query));
    panel.querySelector('[data-health-summary]').textContent=
      (stats.total||0)+' saved · '+review.size+' delisted · '+(stats.due||0)+' queued · '+
      (stats.shared_pool_version===1?'Shared across Sterling users':'Shared pool requires backend update');
    panel.querySelector('[data-health-interval]').value=String(stats.interval_days||30);
    for(const button of panel.querySelectorAll('[data-health-mode]')){
      const active=button.dataset.healthMode===mode;
      button.setAttribute('aria-selected',String(active));
      button.textContent=(button.dataset.healthMode==='delisted'?'Delisted':'Available')+
        ' ('+(button.dataset.healthMode==='delisted'?review.size:Math.max(0,(stats.total||entries.size)-review.size))+')';
    }
    const fingerprint=JSON.stringify([mode,query,filtered.slice(0,80).map(item=>[item.key,item.reason,item.checked_at]),stats.total]);
    if(panel.dataset.displayFingerprint===fingerprint)return;
    panel.dataset.displayFingerprint=fingerprint;
    const list=panel.querySelector('[data-health-list]');
    list.replaceChildren();
    for(const item of filtered.slice(0,80)){
      const row=el('article',null,'health-row');
      const details=el('div',null,'health-row-details');
      details.append(el('strong',item.name));
      const date=item.checked_at?' · '+new Date(item.checked_at*1000).toLocaleDateString():'';
      details.append(el('small',mode==='delisted'?(item.reason||'Unavailable')+date:'In available catalogue'));
      const controls=el('div',null,'health-row-controls');
      const check=el('button','↻','health-icon-btn'),toggle=el('button',mode==='delisted'?'Restore':'Delist','health-action-btn');
      check.type=toggle.type='button';
      check.title='Check every known source';
      check.setAttribute('aria-label','Check sources for '+item.name);
      toggle.setAttribute('aria-label',(mode==='delisted'?'Restore ':'Delist ')+item.name);
      check.onclick=()=>void action('refresh',item.key);
      toggle.onclick=()=>void action(mode==='delisted'?'restore':'review',item.key);
      controls.append(check,toggle);
      row.append(details,controls);list.append(row);
    }
    if(!filtered.length)list.append(el('p',mode==='delisted'?'No delisted streams.':'No matching available streams.','health-empty'));
    if(filtered.length>80)list.append(el('p','Showing 80 of '+filtered.length+' results. Refine your search.','health-footnote'));
  }
  function open(){
    if(!panel){
      panel=el('dialog',null,'media-settings-dialog stream-health-dialog');
      panel.setAttribute('aria-label','Delisted streams');
      panel.innerHTML='<div class="media-health-handle" data-no-swipe role="slider" tabindex="0" aria-label="Delisted window height" aria-valuemin="40" aria-valuemax="95" aria-valuenow="72"></div><header class="health-head"><div><small>CATALOGUE</small><h2 data-health-title></h2></div><button type="button" class="health-close" aria-label="Close delisted streams">×</button></header><p class="health-subline" data-health-summary role="status"></p><div class="health-tabs" role="tablist" aria-label="Stream status"><button type="button" role="tab" data-health-mode="delisted" aria-selected="true">Delisted</button><button type="button" role="tab" data-health-mode="available" aria-selected="false">Available</button></div><input data-health-search type="search" aria-label="Find channel or station" placeholder="Find channel or station"><div class="health-list" data-health-list></div><footer class="health-footer"><button type="button" data-health-refresh>↻ Check all</button><details><summary>Automatic checks</summary><label>Repeat every <select data-health-interval aria-label="Automatic check interval"><option value="15">15 days</option><option value="30">30 days</option><option value="60">60 days</option><option value="90">90 days</option></select></label><p>All known sources are checked before automatic delisting. Uncertain results do not automatically change status.</p></details></footer><p class="health-message" data-health-note role="status" aria-live="polite"></p>';
      document.body.append(panel);
      const handle=panel.querySelector('.media-health-handle');
      let drag=null,frame=0,height=72;
      const resize=value=>{
        height=Math.max(40,Math.min(95,Math.round(value)));
        if(frame)return;
        frame=requestAnimationFrame(()=>{
          frame=0;panel.style.setProperty('--media-sheet-height',height+'dvh');
          handle.setAttribute('aria-valuenow',String(height));
        });
      };
      const reset=()=>{height=72;panel.style.setProperty('--media-sheet-height','72dvh');handle.setAttribute('aria-valuenow','72');};
      handle.addEventListener('pointerdown',e=>{
        if(e.pointerType==='mouse'&&e.button!==0)return;
        drag={id:e.pointerId,y:e.clientY,height};
        handle.setPointerCapture(e.pointerId);
      });
      handle.addEventListener('pointermove',e=>{
        if(drag?.id===e.pointerId)resize(drag.height+(drag.y-e.clientY)/innerHeight*100);
      });
      for(const type of ['pointerup','pointercancel','lostpointercapture'])
        handle.addEventListener(type,()=>{drag=null;});
      handle.addEventListener('keydown',e=>{
        if(!['ArrowUp','ArrowDown','Home','End'].includes(e.key))return;
        e.preventDefault();resize(e.key==='Home'?40:e.key==='End'?95:height+(e.key==='ArrowUp'?10:-10));
      });
      handle.addEventListener('dblclick',()=>resize(height<90?95:72));
      panel.addEventListener('close',reset);
      panel._resetSheet=reset;
      panel.querySelector('[aria-label="Close delisted streams"]').onclick=()=>panel.close();
      panel.querySelector('[data-health-refresh]').onclick=async()=>{await action('refresh');setTimeout(()=>void synchronize(),200);};
      panel.querySelector('[data-health-search]').oninput=render;
      for(const button of panel.querySelectorAll('[data-health-mode]')){
        button.onclick=()=>{
          for(const tab of panel.querySelectorAll('[data-health-mode]'))tab.setAttribute('aria-selected',String(tab===button));
          panel.dataset.displayFingerprint='';render();
        };
      }
      panel.querySelector('[data-health-interval]').onchange=e=>void action('interval',null,Number(e.target.value));
      panel.addEventListener('click',e=>{if(e.target===panel)panel.close();});
      window.SterlingSheetSwipe?.register('.stream-health-dialog[open]',()=>panel.close());
    }
    if(!panel.open){panel._resetSheet?.();panel.showModal();}
    panel.dataset.displayFingerprint='';render();
    const version=manualRevision;
    void request('list').then(result=>acceptIfCurrent(result,version)).catch(error=>note(error.message));
    setTimeout(()=>void synchronize(),250);
  }
  const indexedNames=new Map();
  function selectedChannel(){
    const current=typeof config?.active==='function'?config.active():null;
    if(current)return current;
    // Older backend HTML has no active() adapter; use the index built during
    // asynchronous catalogue reconciliation, not a blocking search on EPG open.
    const title=document.getElementById('tm-now-title')?.textContent?.trim();
    const candidate=title?indexedNames.get(title):null;
    return candidate&&candidate!==false?candidate:null;
  }
  let delistPlacement='about',radioBusy='',radioRefresh=()=>{},queueRefresh=()=>{},activeRadioStation=null;
  const placeAbout=()=>delistPlacement==='about'||delistPlacement==='both';
  const placeQueue=()=>delistPlacement==='queue'||delistPlacement==='both';
  // One placement controls both shortcuts. The underlying delist action
  // remains available even when its About button is visually hidden.
  function refreshQueueShortcut(){
    const kind=config?.kind;
    const queue=kind==='tv'
      ?document.querySelector('#tv-now-playing .tm-now-footer [data-tm-action="queue"]')
      :document.querySelector('#mobile-player-sheet #sheet-queue');
    if(!queue)return;
    let shortcut=queue.parentElement.querySelector('[data-queue-delist]');
    if(!shortcut){
      shortcut=el('button','⊖','media-delisted-shortcut media-queue-delist');
      shortcut.type='button';shortcut.dataset.queueDelist='true';
      shortcut.addEventListener('click',()=>{
        document.querySelector(kind==='tv'
          ?'#tv-now-playing [data-about-delist]'
          :'#mobile-player-sheet [data-about-delist]')?.click();
      });
      queue.before(shortcut);
    }
    const about=document.querySelector(kind==='tv'
      ?'#tv-now-playing [data-about-delist]'
      :'#mobile-player-sheet [data-about-delist]');
    shortcut.hidden=!placeQueue()||!about||about.dataset.delistAvailable!=='true';
    shortcut.disabled=Boolean(about?.disabled);
    shortcut.textContent=about?.textContent||'⊖';
    shortcut.title=about?.title||'Delist';
    shortcut.setAttribute('aria-label',about?.getAttribute('aria-label')||'Delist current '+(kind==='tv'?'channel':'station'));
    shortcut.setAttribute('aria-pressed',about?.getAttribute('aria-pressed')||'false');
  }
  function selectedRadioStation(){
    if(config?.kind!=='radio')return null;
    if(typeof config.active==='function')return config.active()||null;
    // The current radio player publishes its exact station object when it
    // updates the Now Playing view. Do not guess by title (multiple stations
    // can legitimately share a display name).
    if(activeRadioStation)return activeRadioStation;
    // Legacy backend HTML does not yet expose an active adapter. Resolve the
    // visible current title only when unique; never delist an ambiguous station.
    const title=document.getElementById('sheet-about-title')?.textContent?.trim();
    if(!title||title==='Select a station')return null;
    let found=null;
    for(const station of config.catalogue()||[]){
      if(config.name(station)!==title)continue;
      if(found)return null;
      found=station;
    }
    return found;
  }
  function selectedStationPayload(station,k,name){
    const sources=[];
    for(const raw of config.sources(station)||[]){
      try{
        const url=new URL(raw);
        if(!['https:','http:'].includes(url.protocol)||url.username||url.password||url.href.length>4096)continue;
        if(!sources.includes(url.href))sources.push(url.href);
      }catch{}
      if(sources.length>=64)break;
    }
    return sources.length?{key:k,name,sources}:null;
  }
  function confirmManual(result,k,name,previous){
    if(!result||result.key!==k||!['review','available'].includes(result.status)
        ||(result.status==='review')===previous)
      throw Error('The change was not confirmed. Try again.');
    const delisted=result.status==='review',row={key:k,name:result.name||name,reason:result.reason||'Moved manually'};
    if(result.shared_pool_version===1)stats.shared_pool_version=1;
    entries.set(k,{key:k,name:row.name});
    if(delisted)review.set(k,row);
    else review.delete(k);
    revision++;manualRevision++;
    aboutRefresh?.();radioRefresh?.();render();
    setTimeout(()=>config.changed?.(),0);
    return delisted;
  }
  function installRadioDelist(){
    if(config?.kind!=='radio')return;
    const about=document.querySelector('#mobile-player-sheet .media-about');
    if(!about||about.dataset.delistBound==='true')return;
    about.dataset.delistBound='true';
    const heading=about.querySelector('header');
    if(!heading)return;
    const toggle=el('button','⊖','media-about-delist');
    toggle.type='button';toggle.dataset.aboutDelist='true';heading.append(toggle);
    const feedback=el('p',null,'media-about-feedback');
    feedback.setAttribute('role','status');feedback.setAttribute('aria-live','polite');
    feedback.dataset.aboutFeedback='true';about.append(feedback);
    let previousKey='';
    radioRefresh=()=>{
      const station=selectedRadioStation(),k=station?key(station):'';
      const delisted=Boolean(k&&review.has(k));
      toggle.dataset.delistAvailable=String(Boolean(k));
      toggle.hidden=!k||!placeAbout();toggle.disabled=Boolean(radioBusy);
      toggle.setAttribute('aria-pressed',String(delisted));
      toggle.textContent=delisted?'↺':'⊖';
      toggle.title=delisted?'Restore station':'Delist station';
      toggle.setAttribute('aria-label',(delisted?'Restore ':'Delist ')+(station?String(config.name(station)).slice(0,90):'current station'));
      if(previousKey!==k)feedback.textContent='';
      previousKey=k;
      queueRefresh();
    };
    toggle.addEventListener('click',async()=>{
      const station=selectedRadioStation();
      if(!station||radioBusy)return;
      const k=key(station),name=String(config.name(station)||'Station').slice(0,90);
      const wasDelisted=review.has(k);
      radioBusy=k;radioRefresh();feedback.textContent=(wasDelisted?'Restoring ':'Delisting ')+name+'…';
      try{
        const selected=selectedStationPayload(station,k,name);
        if(!selected&&!entries.has(k))throw Error('No valid sources saved for this station.');
        const result=await request('action',{action:wasDelisted?'restore':'review',key:k,
          ...(selected?{station:selected}:{}),compact:true});
        const isDelisted=confirmManual(result,k,name,wasDelisted);
        const message=name+(isDelisted?(stats.shared_pool_version===1?' shared in Sterling Delisted Stations.':' delisted locally; shared pool requires backend update.'):(stats.shared_pool_version===1?' restored across Sterling.':' restored locally.'));
        if(selectedRadioStation()&&key(selectedRadioStation())===k)feedback.textContent=message;
        notify(message);
      }catch(error){
        if(await reconcileManual(k,!wasDelisted,error)){
          const message=name+' saved and verified after reconnecting.';
          if(selectedRadioStation()&&key(selectedRadioStation())===k)feedback.textContent=message;
          notify(message);return;
        }
        const message=(wasDelisted?'Restore':'Delist')+' failed: '+(error?.message||'Service unavailable.');
        if(selectedRadioStation()&&key(selectedRadioStation())===k)feedback.textContent=message;
        notify(message,true);
      }finally{radioBusy='';radioRefresh();}
    });
    const title=document.getElementById('sheet-about-title');
    if(title)new MutationObserver(radioRefresh).observe(title,{childList:true,characterData:true,subtree:true});
    radioRefresh();
  }
  function installPrimaryPlayerSetting(){
    const kind=config?.kind;
    let painting=false;
    const paint=()=>{
      if(painting)return;
      painting=true;
      try {
        const menu=kind==='tv'?document.getElementById('tv-mobile-sheet'):
          document.getElementById('radio-features-sheet');
        if(!menu)return;
        if(kind==='tv'){
          if(!menu.classList.contains('tm-sheet-open'))return;
          if(menu.querySelector('.tm-sheet-title h2')?.textContent?.trim()!=='Your TV, your way')return;
        }else if(!menu.open)return;
        const extras=window.SterlingMediaExtras?.forKind?.(kind)||
          (kind==='tv'?window.tvExtras:null);
        const heading=menu.querySelector(kind==='tv'?'.tm-sheet-title':'header');
        if(!heading||!extras)return;
        // Replace old separate switches with one compact placement control,
        // always placed after the rest of the TV/Radio options.
        menu.querySelectorAll('.media-queue-setting:has([data-media-queue-toggle])').forEach(node=>node.remove());
        let input=menu.querySelector('[data-media-delist-placement]');
        if(!input){
          const group=el('div',null,'media-delist-setting');
          group.innerHTML='<label><strong>Delist icon location</strong><small>Choose where Delist / Restore appears.</small></label><select data-media-delist-placement aria-label="Delist icon location"><option value="off">Off · Hide icon</option><option value="about">About this '+(kind==='tv'?'channel':'station')+'</option><option value="queue">Beside Queue</option><option value="both">Both locations</option></select>';
          const host=menu.querySelector(kind==='tv'?'.tm-sheet-content':'.radio-features-content')||menu.querySelector('.tm-sheet-content')||menu;
          host.append(group);input=group.querySelector('select');
          input.addEventListener('change',()=>extras.setDelistPlacement?.(input.value));
        }
        input.value=extras.getDelistPlacement?.()||'about';
      } finally {
        painting=false;
      }
    };
    if(kind==='tv'){
      const menu=document.getElementById('tv-mobile-sheet');
      if(menu)new MutationObserver(paint).observe(menu,{childList:true});
    }else{
      // The new Radio features sheet is injected after the protected Radio
      // document boots. Run on the next frame after the options action.
      document.addEventListener('click',event=>{
        if(event.target instanceof Element&&event.target.closest('[data-radio-click="82"]'))
          requestAnimationFrame(paint);
      },true);
    }
    window.addEventListener('sterling.media.delist-placement',event=>{
      if(event.detail?.kind!==kind)return;
      const input=document.querySelector(kind==='tv'
        ?'#tv-mobile-sheet [data-media-delist-placement]'
        :'#radio-features-sheet [data-media-delist-placement]');
      if(input)input.value=event.detail.placement||'about';
    });
    paint();
  }
  function enforcePlayerLayout(){
    // A frontend publication precedes (and must not restart) backend TV/Radio
    // templates. Patch their old five-button rows at the same time.
    document.querySelectorAll('#sheet-delisted,#tm-delisted-shortcut,#tv-now-playing [data-tm-action="delisted"]').forEach(button=>button.remove());
    if(config?.kind==='tv'){
      // The template's Queue sheet can still be an older backend revision.
      // Preserve its accessible drag grip but remove only the unnecessary
      // monitor/expand icon placed beside Close.
      const sheet=document.getElementById('tv-mobile-sheet');
      if(sheet&&!sheet.dataset.queueCompatibility){
        sheet.dataset.queueCompatibility='true';
        const paint=()=>{
          const title=sheet.querySelector('.tm-sheet-title h2');
          if(!title||!['Up next','Queue'].includes(title.textContent?.trim()))return;
          title.textContent='Queue';
          sheet.querySelector('.tm-sheet-title [data-tm-action="resize-sheet"]')?.remove();
        };
        new MutationObserver(paint).observe(sheet,{childList:true});
        paint();
      }
      document.querySelectorAll('#tv-now-playing .tm-now-footer [data-tm-action="epg"]').forEach(button=>button.remove());
      document.querySelectorAll('#tv-now-playing .tm-now-more h3').forEach(title=>{
        if(title.textContent?.trim()==='Up next')title.textContent='Queue';
      });
      const controls=document.querySelector('#tv-now-playing .tm-now-controls');
      const oldMute=controls?.querySelector('[data-tm-action="mute"]');
      const oldPip=controls?.querySelector('[data-tm-action="pip"]');
      if(oldMute&&oldPip){
        oldMute.dataset.tmAction='pip';
        oldMute.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="M8 3h11a2 2 0 0 1 2 2v11M5 7h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z"/></svg>';
        oldMute.setAttribute('aria-label','Picture in picture');oldMute.title='Picture in picture';
        oldPip.dataset.tmAction='subscribed-list';
        oldPip.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M12 21s-8-4.5-9.3-9.6C1.1 6.9 4.1 3.5 8 4.2c1.7.3 3.1 1.3 4 2.5 1-1.2 2.4-2.2 4-2.5 3.9-.7 6.9 2.7 5.3 7.2C20 16.5 12 21 12 21z"/></svg>';
        oldPip.setAttribute('aria-label','Subscribed Channels');oldPip.title='Subscribed Channels';
        // Backend code before the frontend rollout has no subscribed-list case.
        // Capture just this legacy control; current templates own their actions.
        oldPip.addEventListener('click',event=>{
          event.preventDefault();event.stopImmediatePropagation();
          document.querySelector('#tv-now-playing [data-tm-action="collapse"]')?.click();
          document.querySelector('#tv-mobile-nav [data-tm-action="library"]')?.click();
          const saved=document.querySelector('.sps-lib-row');
          if(saved?.textContent?.includes('Subscribed Channels'))saved.click();
        },true);
      }
    }
    if(config?.kind!=='radio')return;
    document.querySelectorAll('#mobile-player-sheet .radio-np-actions [data-radio-click="75"]').forEach(button=>button.remove());
    document.querySelectorAll('#mobile-player-sheet .rnp-more h3').forEach(title=>{
      if(title.textContent?.trim()==='Up next')title.textContent='Queue';
    });
    const controls=document.querySelector('.radio-np-controls');
    if(!controls)return;
    const first=controls.querySelector('button:first-child'),last=controls.querySelector('button:last-child');
    if(first?.getAttribute('data-radio-click')==='60'){
      first.removeAttribute('data-radio-click');first.removeAttribute('id');
      first.id='sheet-mini';first.setAttribute('aria-label','Mini player');first.title='Mini player';
      first.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="M8 3h11a2 2 0 0 1 2 2v11M5 7h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z"/></svg>';
      first.addEventListener('click',()=>document.querySelector('#mobile-player-sheet [data-radio-click="70"]')?.click());
    }
    if(last?.getAttribute('data-radio-click')==='29'){
      last.removeAttribute('data-radio-click');
      last.setAttribute('aria-label','Liked Stations');last.title='Liked Stations';
      last.innerHTML='<i class="fa-regular fa-heart" aria-hidden="true"></i>';
      last.addEventListener('click',()=>{
        document.querySelector('#mobile-player-sheet [data-radio-click="70"]')?.click();
        const library=document.querySelector('nav.solid-sp-mob-nav [data-radio-click="64"]');
        if(library){
          library.click();
          const saved=document.querySelector('.sps-lib-row');
          if(saved?.textContent?.includes('Liked Stations'))saved.click();
        }
      });
    }
  }

  let guideRefresh=null,lastChannelKey=null,aboutRefresh=()=>{},noticeTimer=0;
  function notify(message,error=false){
    let node=document.getElementById('sterling-media-feedback-toast');
    if(!node){
      node=el('div',null,'media-feedback-toast');
      node.id='sterling-media-feedback-toast';
      node.setAttribute('role','status');
      node.setAttribute('aria-live','polite');
      document.body.append(node);
    }
    node.textContent=message;node.dataset.error=String(error);node.hidden=false;
    clearTimeout(noticeTimer);
    noticeTimer=setTimeout(()=>{node.hidden=true;},4500);
  }
  function installTvGuide(){
    if(config?.kind!=='tv'||document.documentElement.dataset.sterlingGuideBound==='true')return;
    const player=document.getElementById('tv-now-playing'),about=player?.querySelector('.media-about');
    if(!player||!about)return;
    document.documentElement.dataset.sterlingGuideBound='true';
    let section=player.querySelector('.media-programme-section');
    if(!section){
      section=el('section',null,'tm-now-more media-programme-section');
      section.setAttribute('aria-labelledby','tv-inline-guide-title');
      section.innerHTML='<div class="tm-now-more-head"><h3 id="tv-inline-guide-title">Programme guide</h3><small>Local times</small></div><p data-guide-status role="status" aria-live="polite">Select a channel to view its schedule.</p><button type="button" data-guide-retry hidden>Retry schedule</button><div data-guide-items></div><button type="button" data-guide-more hidden>Show more programmes</button>';
      about.before(section);
    }
    player.querySelectorAll('.tm-now-footer [data-tm-action="epg"]').forEach(button=>button.remove());
    const head=about.querySelector('.tm-now-more-head');
    let toggle=about.querySelector('[data-about-delist]');
    if(!toggle&&head){
      toggle=el('button','⊖','media-about-delist');
      toggle.type='button';toggle.dataset.aboutDelist='true';head.append(toggle);
    }
    let feedback=about.querySelector('[data-about-feedback]');
    if(!feedback){
      feedback=el('p',null,'media-about-feedback');
      feedback.dataset.aboutFeedback='true';
      feedback.setAttribute('role','status');
      feedback.setAttribute('aria-live','polite');
      about.append(feedback);
    }
    const line=section.querySelector('[data-guide-status]'),list=section.querySelector('[data-guide-items]'),
      retry=section.querySelector('[data-guide-retry]'),more=section.querySelector('[data-guide-more]');
    // Horizontal time slots must also be scrollable without touch.
    list.tabIndex=0;list.setAttribute('role','region');
    list.setAttribute('aria-label','Programme timeline');
    let guideKey='',guideData=null,guideTicket=0,guideExpires=0,shown=8,feedbackKey='',busyKey='';
    function updateToggle(){
      const ch=selectedChannel(),k=ch?key(ch):'';
      if(!toggle)return;
      const delisted=Boolean(k&&review.has(k));
      toggle.dataset.delistAvailable=String(Boolean(k));
      toggle.hidden=!k||!placeAbout();toggle.disabled=Boolean(busyKey);
      toggle.setAttribute('aria-pressed',String(delisted));
      const verb=delisted?'Restore':'Delist';
      toggle.setAttribute('aria-label',verb+' '+(ch?String(config.name(ch)).slice(0,90):'current channel'));
      toggle.title=verb+' channel';
      toggle.textContent=delisted?'↺':'⊖';
      if(feedbackKey!==k)feedback.textContent='';
      feedbackKey=k;
      queueRefresh();
    }
    aboutRefresh=updateToggle;
    toggle?.addEventListener('click',async()=>{
      const ch=selectedChannel();
      if(!ch||busyKey)return;
      const k=key(ch),name=String(config.name(ch)||'Channel').slice(0,90);
      const wasDelisted=review.has(k);
      busyKey=k;updateToggle();feedback.textContent=(wasDelisted?'Restoring ':'Delisting ')+name+'…';
      try{
        const selected=selectedStationPayload(ch,k,name);
        if(!selected&&!entries.has(k))throw Error('No valid sources saved for this channel.');
        const result=await request('action',{action:wasDelisted?'restore':'review',key:k,
          ...(selected?{station:selected}:{}),compact:true});
        const isDelisted=confirmManual(result,k,name,wasDelisted);
        const message=name+(isDelisted?(stats.shared_pool_version===1?' shared in Sterling Delisted Channels.':' delisted locally; shared pool requires backend update.'):(stats.shared_pool_version===1?' restored across Sterling.':' restored locally.'));
        if(selectedChannel()&&key(selectedChannel())===k)feedback.textContent=message;
        notify(message);
      }catch(error){
        if(await reconcileManual(k,!wasDelisted,error)){
          const message=name+' saved and verified after reconnecting.';
          if(selectedChannel()&&key(selectedChannel())===k)feedback.textContent=message;
          notify(message);return;
        }
        const message=(wasDelisted?'Restore':'Delist')+' failed: '+(error?.message||'Service unavailable.');
        if(selectedChannel()&&key(selectedChannel())===k)feedback.textContent=message;
        notify(message,true);
      }finally{busyKey='';updateToggle();}
    });
    function paint(data){
      const items=Array.isArray(data?.items)?data.items.slice(0,40):[];
      list.replaceChildren();
      const hour=new Intl.DateTimeFormat(undefined,{hour:'numeric',minute:'2-digit'});
      const day=new Intl.DateTimeFormat(undefined,{weekday:'short',month:'short',day:'numeric'});
      for(const item of items.slice(0,shown)){
        if(typeof item.title!=='string')continue;
        const from=new Date(item.start),until=new Date(item.stop);
        if(!Number.isFinite(from.getTime())||!Number.isFinite(until.getTime()))continue;
        const row=el('div',null,'media-inline-programme');
        row.append(el('strong',item.title.slice(0,180)));
        const now=from.getTime()<=Date.now()&&until.getTime()>Date.now();
        row.append(el('small',(now?'ON NOW · ':'')+day.format(from)+' · '+hour.format(from)+'–'+hour.format(until)));
        if(now)row.classList.add('media-inline-current');
        if(typeof item.description==='string'&&item.description.trim())row.append(el('p',item.description.slice(0,240)));
        list.append(row);
      }
      more.hidden=shown>=items.length;
      retry.hidden=items.length>0;retry.disabled=false;
      line.textContent=items.length?items.length+' upcoming programmes'+(typeof data?.source==='string'&&data.source?' · '+data.source.slice(0,80):''):
        (typeof data?.message==='string'&&data.message?data.message:'No verified programme schedule available.');
    }
    more.onclick=()=>{shown=Math.min(40,shown+8);paint(guideData);};
    retry.onclick=()=>guideRefresh?.(true);
    guideRefresh=(force=false)=>{
      updateToggle();
      const ch=selectedChannel();
      if(!ch){
        if(guideKey){guideTicket++;guideKey='';guideData=null;}
        line.textContent='Select a channel to view its schedule.';
        list.replaceChildren();more.hidden=true;retry.hidden=true;
        return;
      }
      if(player.hidden||!player.getClientRects().length)return;
      const k=key(ch);
      if(!force&&k===guideKey&&Date.now()<guideExpires)return;
      guideKey=k;guideData=null;shown=8;guideExpires=Date.now()+300000;
      // Invalidate any previous in-flight response, including a different channel.
      const ticket=++guideTicket,previous=force?null:guideState(ch);
      if(previous&&!previous.pending){guideData=previous;guideExpires=Date.now()+30000;paint(guideData);return;}
      line.textContent='Loading programme schedule…';
      list.replaceChildren();more.hidden=true;retry.hidden=true;retry.disabled=true;
      void loadGuide(ch,force).then(data=>{
        if(ticket!==guideTicket||guideKey!==k||!data)return;
        guideData=data;guideExpires=Date.now()+(data.items.length?300000:30000);
        paint(guideData);
      });
    };
    const oldRail=window.openRightRailEpg;
    if(typeof oldRail==='function'&&!oldRail.sterlingGuideWrapped){
      const openRail=function(...args){
        if(matchMedia('(max-width:767px), (max-width:1024px) and (max-height:600px)').matches){
          guideRefresh?.();section.scrollIntoView({behavior:'smooth',block:'start'});return;
        }
        return oldRail.apply(this,args);
      };
      openRail.sterlingGuideWrapped=true;window.openRightRailEpg=openRail;
    }
    document.addEventListener('click',event=>{
      const button=event.target instanceof Element?event.target.closest('[data-tm-action="epg"]'):null;
      if(!button)return;
      event.preventDefault();event.stopImmediatePropagation();
      document.querySelector('#tv-mobile-sheet [data-tm-action="close-sheet"]')?.click();
      guideRefresh?.();section.scrollIntoView({behavior:'smooth',block:'start'});
    },true);
    updateToggle();
  }
      function report(station,success){
    if(!config||!station||(!success&&navigator.onLine===false))return;
    const k=key(station),tag=k+'|'+String(success),now=Date.now();
    if(now-(recentReports.get(tag)||0)<60000)return;
    recentReports.set(tag,now);
    if(recentReports.size>300)recentReports.clear();
    const version=manualRevision;
    void (async()=>{try{
      if(!entries.has(k)){
        const sources=config.sources(station).filter(Boolean);
        if(sources.length)await request('sync',{stations:[{key:k,name:config.name(station).slice(0,240),sources}]});
      }
      acceptIfCurrent(await request('action',{action:success?'playing':'failed',key:k}),version);
    }catch(error){recentReports.delete(tag);if(panel?.open)note(error.message);}})();
  }

  function disableTvSwipeToMinimize(){
    if(config?.kind!=='tv'||!window.matchMedia?.('(max-width: 1023px), (pointer: coarse)').matches)return;
    const panel=document.getElementById('tv-now-playing');
    if(!panel||panel.dataset.swipeDismissDisabled==='true')return;
    panel.dataset.swipeDismissDisabled='true';
    let start=null;
    panel.addEventListener('touchstart',event=>{
      start=event.touches.length===1&&!event.target.closest('button,input,select,textarea,a')
        ?{x:event.touches[0].clientX,y:event.touches[0].clientY}:null;
    },{capture:true,passive:true});
    panel.addEventListener('touchend',event=>{
      if(!start||!event.changedTouches.length){start=null;return;}
      const dx=event.changedTouches[0].clientX-start.x;
      const dy=event.changedTouches[0].clientY-start.y;
      start=null;
      // The old backend TV template still minimizes for downward swipes over
      // ~85px. Block only those gesture completions before its touchend
      // listener; never cancel native scroll or interfere with tap controls.
      // There is deliberately NO allowed downward distance, however long.
      if(dy>=75&&Math.abs(dx)<dy/2)event.stopImmediatePropagation();
    },{capture:true,passive:true});
    panel.addEventListener('touchcancel',()=>{start=null;},{capture:true,passive:true});
  }
  /* The committed media iframe can outlive the frontend release that owns its
   * inline scroll handlers. Capture just the active player scroller before the
   * old template's target-phase handler writes a BODY-wide CSS variable on
   * every touch frame or synchronously appends 30 artwork cards. The media
   * itself keeps playing; ordinary browser scrolling is never prevented. */
  function installMobileScrollPriority(){
    if(!window.matchMedia?.('(max-width: 1023px), (pointer: coarse)').matches)return;
    const tv=config?.kind==='tv';
    const scroller=document.getElementById(tv?'tv-now-playing':'mobile-player-sheet');
    if(!scroller||scroller.dataset.scrollPriorityBound==='true')return;
    scroller.dataset.scrollPriorityBound='true';
    const stage=tv?document.getElementById('player-stage'):null;
    const more=scroller.querySelector(tv?'[data-tm-action="related-more"]':'.rnp-show-more');
    let frame=0,ticket=0,lastShift=-1;
    const clearStage=()=>{
      if(stage){stage.style.removeProperty('transform');lastShift=-1;}
    };
    if(tv){
      new MutationObserver(()=>{
        if(!document.body.classList.contains('tm-now-open'))clearStage();
      }).observe(document.body,{attributes:true,attributeFilter:['class']});
    }
    const appendIfNeeded=()=>{
      ticket=0;
      if(!more||more.hidden||!scroller.isConnected)return;
      if(scroller.scrollTop+scroller.clientHeight<scroller.scrollHeight-440)return;
      // Retain the template's existing queue/paging action; postpone its DOM
      // writes until the touch frame has finished. This also keeps keyboard
      // and explicit Show more controls working.
      more.click();
    };
    const paint=()=>{
      frame=0;
      const visible=tv?document.body.classList.contains('tm-now-open'):
        scroller.classList.contains('drawer-visible');
      if(!visible)return;
      if(tv&&stage){
        const shift=Math.min(Math.max(0,scroller.scrollTop),Math.max(300,window.innerHeight));
        if(shift!==lastShift){
          lastShift=shift;
          // Set the transform on the isolated video layer, not on BODY:
          // never invalidate every radio/TV shelf during a swipe.
          stage.style.setProperty('transform',`translate3d(0,${-shift}px,0)`,'important');
        }
      }
      if(more&&!more.hidden&&!ticket&&scroller.scrollTop+scroller.clientHeight>=scroller.scrollHeight-440){
        ticket=setTimeout(appendIfNeeded,70);
      }
    };
    document.addEventListener('scroll',event=>{
      if(event.target!==scroller)return;
      // The original template re-computed the video transform and inserted
      // whole recommendation pages synchronously on every scroll event.
      // Handle only these player scrollers; other page/list scrolling remains
      // untouched. stopPropagation does not cancel the native scroll gesture.
      event.stopPropagation();
      if(!frame)frame=requestAnimationFrame(paint);
    },{capture:true,passive:true});
  }

 // A live audio stream can stall after the initial 'playing' event. The radio
 // startup watchdog is deliberately cleared on 'playing', and the background
 // resume guard only handles paused media. Recover from mid-stream buffering
 // without overriding an explicit user pause or an inactive Echo workspace.
 function installRadioPlaybackRecovery(){
   if(config?.kind!=='radio')return;
   const media=document.getElementById('audio-engine');
   if(!media||media.dataset.sterlingRecoveryInstalled==='1')return;
   media.dataset.sterlingRecoveryInstalled='1';
   let pending=0,recoveryWindowStart=0,recoveryCount=0;
   const cancel=()=>{if(pending){clearTimeout(pending);pending=0;}};
   const allowed=()=>typeof radioHostActive!=='undefined'&&radioHostActive&&
     typeof userPaused!=='undefined'&&!userPaused&&
     typeof activeStream!=='undefined'&&!!activeStream;
   function schedule(delay){
     cancel();
     if(!allowed())return;
     const generation=playbackRevision,station=activeStream;
     pending=setTimeout(()=>{
       pending=0;
       if(!allowed()||playbackRevision!==generation||activeStream!==station||!media.isConnected)return;
       // A temporary wait resolved by the browser is not a reason to retune.
       if(!media.paused&&media.readyState>=3)return;
       const now=Date.now();
       if(!recoveryWindowStart||now-recoveryWindowStart>90000){
         recoveryWindowStart=now;recoveryCount=0;
       }
       if(recoveryCount>=2){
         userPaused=true;media.pause();
         showToast('Broadcast interrupted. Tap play to reconnect.');
         return;
       }
       recoveryCount++;
       const urls=[station.streamUrl,...(Array.isArray(station.backupUrls)?station.backupUrls:[])];
       // Switch to an untried broadcaster URL first. When the broadcaster has
       // only one URL, reopen its transport once instead of remaining silent.
       const remaining=urls.some(url=>url&&!radioAttemptedStreams.has(url));
       if(remaining) switchBackupServer();
       else startPlayback(station,radioAttemptUrl||station.streamUrl);
     },delay);
   }
   media.addEventListener('playing',cancel);
   media.addEventListener('pause',cancel);
   media.addEventListener('waiting',()=>schedule(12000));
   media.addEventListener('stalled',()=>schedule(12000));
   media.addEventListener('error',()=>schedule(350));
   media.addEventListener('ended',()=>schedule(350));
   document.addEventListener('visibilitychange',()=>{
     if(!document.hidden&&allowed()&&media.readyState<3)schedule(12000);
   });
   addEventListener('pagehide',cancel,{once:true});
 }
 window.SterlingStreamHealth=Object.freeze({get revision(){return revision;},attach(options){
    config=options;enforcePlayerLayout();queueRefresh=refreshQueueShortcut;installTvGuide();installRadioDelist();refreshQueueShortcut();installPrimaryPlayerSetting();disableTvSwipeToMinimize();installMobileScrollPriority();installRadioPlaybackRecovery();if(attached)return;attached=true;
    if(config.kind==='tv'){
      const title=document.getElementById('tm-now-title');
      if(title)new MutationObserver(()=>{
        const current=title.textContent?.trim()||'';
        if(current===lastChannelKey)return;
        lastChannelKey=current;guideRefresh?.();
      }).observe(title,{childList:true,subtree:true,characterData:true});
    }
    setTimeout(()=>void synchronize(),5000);
    // Reconcile catalogue changes without repeatedly walking thousands of items on the UI thread.
    setInterval(()=>{if(!document.hidden)void synchronize();},900000);
    // A delist by another Sterling user must appear without a page reload;
    // only fetch the small per-user status projection, never resync the full
    // catalogue on every poll. Hidden/inactive media pages remain idle.
    setInterval(()=>{if(!document.hidden&&!busy)void request('list').then(accept).catch(()=>{});},60000);
    setInterval(()=>{if(panel?.open&&!busy){const version=manualRevision;void request('list').then(result=>acceptIfCurrent(result,version)).catch(error=>note(error.message));}},10000);
  },open,report,setDelistPlacement(kind,placement){
    if(kind!==config?.kind||!['off','about','queue','both'].includes(placement))return;
    delistPlacement=placement;
    aboutRefresh();radioRefresh();refreshQueueShortcut();
  },setQueueDelistVisibility(kind,enabled){
    if(kind!==config?.kind||typeof enabled!=='boolean')return;
    this.setDelistPlacement(kind,enabled?'both':'about');
  },radioStationChanged(station){
    if(config?.kind!=='radio')return;
    // Exact identity is preferred over a catalogue-wide title lookup.
    activeRadioStation=station||null;radioRefresh();
  },refreshProgrammeGuide(force=false){guideRefresh?.(force);},
  programmeGuide(station,force=false){return loadGuide(station,force);},
  cachedProgrammeGuide(station){return guideState(station);},channelChanged(station){
    if(!config||config.kind!=='tv'||!station)return;
    const current=key(station);
    if(current===lastChannelKey)return;
    lastChannelKey=current;aboutRefresh?.();guideRefresh?.();
  },isAvailable(station){return !config||!review.has(key(station));}});
})();
