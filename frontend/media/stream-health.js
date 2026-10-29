/* Host-authenticated, database-backed catalogue checks. No bearer enters this frame. */
(()=>{
 let config,revision=0,sequence=0,pending=new Map(),review=new Map(),entries=new Map(),busy=false,lastSync=0,stats={total:0,due:0,interval_days:30},panel,attached=false;
  const recentReports=new Map();
  const delistedName=()=>config?.kind==='tv'?'Delisted channels':'Delisted stations';
 const request=(op,body)=>new Promise((resolve,reject)=>{
  if(parent===window)return reject(Error('Open this player in Sterling to use database checks.'));
  const requestId='health-'+(++sequence),timer=setTimeout(()=>{pending.delete(requestId);reject(Error('Stream checks are reconnecting. Try again.'));},25000);
  pending.set(requestId,{resolve,reject,timer});parent.postMessage({type:'sterling.media.health',kind:config.kind,requestId,op,body},'*');
 });
 addEventListener('message',e=>{if(e.source!==parent||e.data?.type!=='sterling.media.health.result')return;const p=pending.get(e.data.requestId);if(!p)return;clearTimeout(p.timer);pending.delete(e.data.requestId);e.data.error?p.reject(Error(e.data.error)):p.resolve(e.data.result);});
 const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text)n.textContent=text;if(cls)n.className=cls;return n;};
 const key=station=>String(config.key(station));
 const norm=s=>String(s||'').toLowerCase().replace(/\b(?:\d{3,4}p|hd|live)\b/g,'').replace(/[^\p{L}\p{N}]/gu,'');
 async function catalogue(){
  const yieldUI=()=>new Promise(resolve=>setTimeout(resolve,0));
  const items=config.catalogue()||[],groups=new Map(),nextEntries=new Map();let processed=0;indexedNames.clear();
  for(const station of items){if(++processed%150===0)await yieldUI();const k=key(station);if(!k||k.length>2048)continue;const title=config.name(station)||'Untitled';const group=norm(title)+'|'+norm(config.context?.(station));let urls=groups.get(group);if(!urls){urls=new Set();groups.set(group,urls);}for(const url of config.sources(station)||[]){try{const u=new URL(url);if(['https:','http:'].includes(u.protocol)&&!u.username&&!u.password&&u.href.length<=4096)urls.add(u.href);}catch{}}nextEntries.set(k,{key:k,name:title.slice(0,240),group});
    if(config.kind==='tv'&&title){if(!indexedNames.has(title))indexedNames.set(title,station);else if(indexedNames.get(title)?.url!==station.url)indexedNames.set(title,false);}}
  const out=[];let digest=2166136261;
  processed=0;
  for(const entry of nextEntries.values()){if(++processed%150===0)await yieldUI();const sources=[...(groups.get(entry.group)||[])];if(!sources.length||sources.length>64)continue;const row={key:entry.key,name:entry.name,sources};out.push(row);for(const ch of row.key+row.name+sources.join('|'))digest=Math.imul(digest^ch.charCodeAt(0),16777619);}
  entries=nextEntries;
  if(guideRefresh)guideRefresh();
  return {stations:out,digest:'catalogue-v1:'+out.length+':'+(digest>>>0).toString(16)};
 }
 function accept(result){const before=[...review.keys()].join('|');stats=result;review=new Map((result.review||[]).map(row=>[row.key,row]));if(before!==[...review.keys()].join('|')){revision++;config.changed?.();}render();}
 async function synchronize(force=false){
  if(busy||!config||(!force&&Date.now()-lastSync<900000))return;busy=true;
  try{
   const status=await request('list');accept(status);
   if(!force && document.hidden)return;
   const data=await catalogue();
   if(status.digest!==data.digest){
    let batch=[],bytes=0;
    const flush=async()=>{if(!batch.length)return;await request('sync',{stations:batch,digest:data.digest});batch=[];bytes=0;await new Promise(resolve=>setTimeout(resolve,100));};
    for(const station of data.stations){const size=new TextEncoder().encode(JSON.stringify(station)).length;if(batch.length>=100||bytes+size>440000)await flush();batch.push(station);bytes+=size;}await flush();
    await request('sync',{stations:[],digest:data.digest,complete:true});accept(await request('list'));
   }
   lastSync=Date.now();note('Catalogue synchronized. Checks run in the background, one stream at a time.');
  }catch(error){note(error.message);}finally{busy=false;render();}
 }
 function note(text){const node=panel?.querySelector('[data-health-note]');if(node&&node.textContent!==text)node.textContent=text;}
 async function action(operation,key=null,interval_days=null){
    try{
      accept(await request('action',{action:operation,key,interval_days}));
      note(operation==='refresh'?'Checks queued. Streams are tested one at a time; playback is unaffected.':operation==='interval'?'Automatic check frequency saved to your account.':'Channel list updated.');
    }catch(error){note(error.message);}
  }
 function render(){
    if(!panel?.open)return;
    panel.querySelector('[data-health-title]').textContent=delistedName();
    const mode=panel.querySelector('[data-health-mode][aria-selected=true]')?.dataset.healthMode||'delisted';
    const query=panel.querySelector('[data-health-search]').value.trim().toLowerCase();
    const all=mode==='delisted'?[...review.values()]:[...entries.values()].filter(item=>!review.has(item.key));
    const filtered=all.filter(item=>item.name.toLowerCase().includes(query));
    panel.querySelector('[data-health-summary]').textContent=
      (stats.total||0)+' saved · '+review.size+' delisted · '+(stats.due||0)+' queued';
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
    void request('list').then(accept).catch(error=>note(error.message));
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
      document.querySelectorAll('#tv-now-playing .tm-now-more h3').forEach(title=>{
        if(title.textContent?.trim()==='Up next')title.textContent='Queue';
      });
      const controls=document.querySelector('#tv-now-playing .tm-now-controls');
      const oldMute=controls?.querySelector('[data-tm-action="mute"]');
      const oldPip=controls?.querySelector('[data-tm-action="pip"]');
      if(oldMute&&oldPip){
        oldMute.dataset.tmAction='pip';
        oldMute.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="2" y="3" width="20" height="18" rx="2"/><rect x="12" y="11" width="8" height="7" rx="1"/></svg>';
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
    document.querySelectorAll('#mobile-player-sheet .rnp-more h3').forEach(title=>{
      if(title.textContent?.trim()==='Up next')title.textContent='Queue';
    });
    const controls=document.querySelector('.radio-np-controls');
    if(!controls)return;
    const first=controls.querySelector('button:first-child'),last=controls.querySelector('button:last-child');
    if(first?.getAttribute('data-radio-click')==='60'){
      first.removeAttribute('data-radio-click');first.removeAttribute('id');
      first.id='sheet-mini';first.setAttribute('aria-label','Mini player');first.title='Mini player';
      first.innerHTML='<i class="fa-solid fa-clone" aria-hidden="true"></i>';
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
    let guideRefresh=null,lastChannelKey=null;
  function installTvGuide(){
    if(config?.kind!=='tv'||document.documentElement.dataset.sterlingGuideBound==='true')return;
    document.documentElement.dataset.sterlingGuideBound='true';
    let guide, serial=0;
    const addRow=(holder,tag,title,sub)=>{
      const row=el('div',null,'media-guide-entry');
      row.append(el(tag,title),el('small',sub));holder.append(row);
      return row;
    };
    function showGuide(){
      // Browser-native guide, detached from HLS playback and heavy queue rendering.
      if(!guide){
        guide=el('dialog',null,'media-guide-dialog');
        guide.setAttribute('aria-label','Programme guide');
        guide.innerHTML='<div class="media-guide-handle" data-no-swipe role="slider" tabindex="0" aria-label="Programme guide height" aria-valuemin="40" aria-valuemax="95" aria-valuenow="72"></div><header><h2>Programme guide</h2><div class="media-guide-toolbar"><button type="button" data-guide-toggle aria-label="Delist current channel" title="Delist current channel" aria-pressed="false">⊖</button><button type="button" aria-label="Close programme guide">×</button></div></header><strong data-guide-name></strong><p data-guide-detail></p><div data-guide-items aria-live="polite"></div><p class="media-guide-footnote">Times are shown in your device timezone. Listings depend on the EPG source.</p>';
        document.body.append(guide);
        const handle=guide.querySelector('.media-guide-handle');
        let pointer=null,frame=0,nextHeight=72;
        const resize=amount=>{
          nextHeight=Math.max(40,Math.min(95,Math.round(amount)));
          if(frame)return;
          frame=requestAnimationFrame(()=>{
            frame=0;guide.style.setProperty('--media-sheet-height',nextHeight+'dvh');
            handle.setAttribute('aria-valuenow',String(nextHeight));
          });
        };
        const reset=()=>{nextHeight=72;guide.style.setProperty('--media-sheet-height','72dvh');handle.setAttribute('aria-valuenow','72');};
        handle.addEventListener('pointerdown',e=>{
          if(e.pointerType==='mouse'&&e.button!==0)return;
          pointer={id:e.pointerId,y:e.clientY,height:nextHeight};
          handle.setPointerCapture(e.pointerId);
        });
        handle.addEventListener('pointermove',e=>{
          if(pointer?.id!==e.pointerId)return;
          resize(pointer.height+(pointer.y-e.clientY)/innerHeight*100);
        });
        for(const type of ['pointerup','pointercancel','lostpointercapture'])
          handle.addEventListener(type,()=>{pointer=null;});
        handle.addEventListener('keydown',e=>{
          if(!['ArrowUp','ArrowDown','Home','End'].includes(e.key))return;
          e.preventDefault();resize(e.key==='Home'?40:e.key==='End'?95:
            nextHeight+(e.key==='ArrowUp'?10:-10));
        });
        handle.addEventListener('dblclick',()=>resize(nextHeight<90?95:72));
        guide.addEventListener('close',()=>{serial++;reset();});
        guide._resetSheet=reset;
        guide.querySelector('[aria-label="Close programme guide"]').onclick=()=>guide.close();
        guide.querySelector('[data-guide-toggle]').onclick=async()=>{
          const selected=selectedChannel();
          if(!selected)return;
          const toggle=guide.querySelector('[data-guide-toggle]');
          toggle.disabled=true;
          try{
            const k=key(selected),isDelisted=review.has(k);
            if(!entries.has(k)){
              const sources=config.sources(selected).filter(Boolean);
              if(!sources.length)throw Error('No sources for this channel.');
              await request('sync',{stations:[{key:k,name:String(config.name(selected)).slice(0,240),sources}]});
              entries.set(k,{key:k,name:config.name(selected)});
            }
            const result=await request('action',{action:isDelisted?'restore':'review',key:k});
            accept(result);updateGuideToggle();
          }catch(error){guide.querySelector('[data-guide-detail]').textContent=error.message||'Could not update this channel.';}
          finally{toggle.disabled=false;}
        };
        guide.addEventListener('click',e=>{if(e.target===guide)guide.close();});
      }
      const selected=selectedChannel();
      const title=(selected?String(config.name(selected)||''):
                  (document.getElementById('tv-about-title')?.textContent||document.getElementById('tm-now-title')?.textContent||'')).trim();
      // Reading the current channel must be O(1); traversing thousands of channels
      // synchronously here freezes some mobile WebKit players.
      const channelId=selected&&String(config.name(selected))===title?
        String(selected.channelId||'').slice(0,160):'';
      guide.querySelector('[data-guide-name]').textContent=title||'Live channel';
      updateGuideToggle();
      guide.querySelector('[data-guide-detail]').textContent=
        document.getElementById('tv-about-meta')?.textContent||'Live television';
      const holder=guide.querySelector('[data-guide-items]');
      holder.replaceChildren(el('p','Loading programme information…'));
      if(!guide.open){guide._resetSheet?.();guide.showModal();}
      const ticket=++serial;
      if(!title&&!channelId){holder.replaceChildren(el('p','Select a channel to see its guide.'));return;}
      void request('epg',{channel_id:channelId,name:title}).then(result=>{
        if(ticket!==serial||!guide.open)return;
        holder.replaceChildren();
        if(!result||!Array.isArray(result.items)||!result.items.length){
          const reason=typeof result?.message==='string'?result.message:'No verified programme schedule available.';
          holder.append(el('p',reason,'media-guide-empty'));return;
        }
        const time=new Intl.DateTimeFormat(undefined,{hour:'numeric',minute:'2-digit'});
        const day=new Intl.DateTimeFormat(undefined,{weekday:'short',month:'short',day:'numeric'});
        const now=Date.now();
        for(const item of result.items.slice(0,40)){
          if(typeof item.title!=='string'||typeof item.start!=='string'||typeof item.stop!=='string')continue;
          const from=new Date(item.start),until=new Date(item.stop);
          if(!Number.isFinite(from.getTime())||!Number.isFinite(until.getTime()))continue;
          const active=from.getTime()<=now&&until.getTime()>now;
          const subtitle=day.format(from)+' · '+time.format(from)+'–'+time.format(until);
          const row=addRow(holder,'strong',item.title.slice(0,180),(active?'ON NOW · ':'')+subtitle);
          if(active)row.classList.add('media-guide-live');
          if(typeof item.description==='string'&&item.description.trim()){
            row.append(el('p',item.description.slice(0,240)));
          }
        }
        if(!holder.children.length)holder.append(el('p','No upcoming programmes supplied.','media-guide-empty'));
        if(result.message)guide.querySelector('.media-guide-footnote').textContent=result.message;
      }).catch(error=>{
        if(ticket===serial&&guide.open)holder.replaceChildren(el('p',error.message||'Programme guide unavailable.','media-guide-empty'));
      });
    }
    function updateGuideToggle(){
      const button=guide?.querySelector('[data-guide-toggle]');if(!button)return;
      const station=selectedChannel();
      const listed=Boolean(station&&review.has(key(station)));
      button.hidden=!station;
      button.setAttribute('aria-pressed',String(listed));
      const label=(listed?'Restore':'Delist')+' current channel';
      button.setAttribute('aria-label',label);button.title=label;
      button.textContent=listed?'↺':'⊖';
    }
    guideRefresh=()=>{if(guide?.open)showGuide();};
    // The YouTube/Netflix rail uses an older onclick handler instead of
    // data-tm-action=epg. Send both entry points through the same lightweight guide.
    const legacyRail=window.openRightRailEpg;
    if(typeof legacyRail==='function'&&!legacyRail.sterlingGuideWrapped){
      const openRail=function(...args){
        if(matchMedia('(max-width:767px), (max-width:1024px) and (max-height:600px)').matches){
          showGuide();return;
        }
        return legacyRail.apply(this,args);
      };
      openRail.sterlingGuideWrapped=true;
      window.openRightRailEpg=openRail;
    }
    document.addEventListener('click',event=>{
      const trigger=event.target instanceof Element?event.target.closest('[data-tm-action="epg"]'):null;
      if(!trigger)return;
      event.preventDefault();event.stopImmediatePropagation();showGuide();
    },true);
  }
      function report(station,success){
    if(!config||!station||(!success&&navigator.onLine===false))return;
    const k=key(station),tag=k+'|'+String(success),now=Date.now();
    if(now-(recentReports.get(tag)||0)<60000)return;
    recentReports.set(tag,now);
    if(recentReports.size>300)recentReports.clear();
    void (async()=>{try{
      if(!entries.has(k)){
        const sources=config.sources(station).filter(Boolean);
        if(sources.length)await request('sync',{stations:[{key:k,name:config.name(station).slice(0,240),sources}]});
      }
      accept(await request('action',{action:success?'playing':'failed',key:k}));
    }catch(error){recentReports.delete(tag);if(panel?.open)note(error.message);}})();
  }
 window.SterlingStreamHealth=Object.freeze({get revision(){return revision;},attach(options){
    config=options;enforcePlayerLayout();installTvGuide();if(attached)return;attached=true;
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
    setInterval(()=>{if(panel?.open&&!busy)void request('list').then(accept).catch(error=>note(error.message));},10000);
  },open,report,channelChanged(station){
    if(!config||config.kind!=='tv'||!station)return;
    const current=key(station);
    if(current===lastChannelKey)return;
    lastChannelKey=current;guideRefresh?.();
  },isAvailable(station){return !config||!review.has(key(station));}});
})();
