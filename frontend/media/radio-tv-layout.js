/* Radio uses TV's watch/browse hierarchy without replacing its playback,
   station-source, tuning or owner-scoped preference engines. No polling. */
(()=>{
  const root=document.documentElement;root.classList.add('radio-tv-layout');
  const $=id=>document.getElementById(id);
  const paths={home:'M3 10 12 3l9 7v11h-6v-7H9v7H3z',search:'M21 21l-5-5M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0',library:'M4 3v18M9 3v18M14 4l5-1 3 17-5 1z',plus:'M12 4v16M4 12h16',check:'m5 12 4 4L20 5',down:'m5 9 7 7 7-7',close:'m6 6 12 12M6 18 18 6',more:'M5 12h.01M12 12h.01M19 12h.01',previous:'M5 4v16M19 4 7 12l12 8z',next:'M19 4v16M5 4l12 8-12 8z',heart:'M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8z',queue:'M3 5h18M3 10h18M3 15h10m3 0 5 4-5 4z',settings:'M4 7h16M4 17h16M8 3v8M16 13v8',clock:'M12 7v5l3 2M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0',screen:'M3 4h18v16H3zM8 8h10v7H8z',surprise:'M16 3h5v5M4 20L21 3M21 16v5h-5M15 15l6 6M4 4l5 5',volume:'M11 4 5 9H2v6h3l6 5zM15 8a6 6 0 0 1 0 8M18 5a10 10 0 0 1 0 14'};
  const icon=name=>`<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]||paths.settings}"/></svg>`;
  const glyph=(node,name)=>{if(node)node.innerHTML=icon(name);};
  const app=$('spotify-app'),canvas=app.querySelector('main.sp-canvas-bg'),workspace=canvas.parentElement;
  workspace.classList.add('radio-watch-workspace');canvas.classList.add('radio-watch-scroll');
  const library=workspace.querySelector('aside'),rail=$('sp-np-art').closest('aside'),footer=app.querySelector('.solid-sp-footer');
  const scene=document.createElement('section');scene.id='radio-watch-scene';scene.setAttribute('aria-label','Radio player');
  const column=document.createElement('div');column.className='radio-watch-column';
  const stage=document.createElement('div');stage.id='radio-watch-stage';
  const cover=$('sp-np-art').parentElement;cover.className='radio-watch-cover';
  const identity=document.createElement('div');identity.className='radio-watch-identity';identity.innerHTML='<strong id="radio-watch-name"></strong><small id="radio-watch-frequency"></small>';
  cover.append(identity);stage.append(cover);
  const tools=document.createElement('div');tools.className='radio-watch-tools';tools.innerHTML=`<button type="button" data-radio-click="82" aria-label="Radio options">${icon('more')}</button>`;stage.append(tools);
  footer.classList.remove('solid-sp-footer');footer.classList.add('radio-watch-transport');stage.append(footer);
  const metadata=$('sp-np-title').parentElement.parentElement;metadata.className='radio-watch-metadata';
  const actions=document.createElement('div');actions.className='radio-watch-metadata-actions';
  for(const [label,action] of [['Station sources',openRadioSources],['Radio tuner',openMobileTuner]]){const b=document.createElement('button');b.type='button';b.textContent=label;b.addEventListener('click',action);actions.append(b);}
  metadata.append(actions);column.append(stage,metadata);
  library.classList.add('radio-watch-queue');library.setAttribute('aria-label','Up next');
  library.querySelector('span').textContent='UP NEXT · PLAYING QUEUE';
  const legacyTabs=library.children[1];legacyTabs.hidden=true;legacyTabs.style.display='none';
  $('sp-library-list').hidden=true;
  const queueTabs=document.createElement('div');queueTabs.className='radio-queue-tabs';
  const queueList=document.createElement('div');queueList.className='radio-queue-items';
  library.append(queueTabs,queueList);let queueKind='suggested',queueSignature='',queueInputs='';
  $('sp-lib-counter').hidden=true;const queueCount=document.createElement('span');library.firstElementChild.append(queueCount);
  // One relatedness engine (media/discovery.js) drives Up next, Next/Previous
  // fallback and the Explore canvas, so suggestions follow the station playing.
  const discovery=window.SterlingDiscovery?.create({kind:'radio',noun:'station',nouns:'stations',
    items:()=>MASTER_POOL,key:s=>s.id,title:s=>s.title,art:s=>getStationIdentityThumbnail(s),
    country:s=>s.country,languages:s=>s.languages,tags:s=>s.tags,pop:s=>s.pop,facet:s=>s.band||s.category||'',
    current:()=>activeStream,recent:()=>recentsList,liked:()=>likedStations,
    play:(station,list)=>{radioRowQueue=list&&list.length>1?list:null;playStationById(station.id);}});
  window.radioDiscovery=discovery;
  const smartQueue=document.createElement('div');library.append(smartQueue);if(discovery)discovery.mountQueue(smartQueue);
  for(const [key,label] of [['suggested','Up next'],['recent','History'],['liked','Liked']]){const b=document.createElement('button');b.type='button';b.textContent=label;b.dataset.queueKind=key;b.addEventListener('click',()=>{queueKind=key;renderQueue();});queueTabs.append(b);}
  function renderQueue(){
    if(innerWidth<1024)return;
    const smart=Boolean(discovery)&&queueKind==='suggested';smartQueue.hidden=!smart;queueList.hidden=smart;
    if(smart){for(const b of queueTabs.children)b.setAttribute('aria-pressed',String(b.dataset.queueKind===queueKind));queueCount.textContent='';discovery.refresh();return;}
    const inputs=[queueKind,activeStream?.id,MASTER_POOL.length,radioRowQueue?.length,radioRowQueue?.[0]?.id,recentsList.length,recentsList[0]?.id,likedStations.map(s=>s.id).join(',')].join('|');
    if(inputs===queueInputs)return;queueInputs=inputs;
    const anchor=activeStream||starterStations[0];
    const pool=queueKind==='recent'?recentsList:queueKind==='liked'?likedStations:[...(radioRowQueue||[]),...computeSimilarChannels(anchor),...starterStations,...catalogItems.slice(0,24)];
    const seen=new Set();const stations=pool.filter(s=>s&&(queueKind!=='suggested'||s.id!==activeStream?.id)&&!seen.has(s.id)&&seen.add(s.id)).slice(0,24);
    for(const b of queueTabs.children)b.setAttribute('aria-pressed',String(b.dataset.queueKind===queueKind));
    const signature=queueKind+'|'+stations.map(s=>s.id+'|'+s.title+'|'+s.artwork).join(';');if(signature===queueSignature)return;queueSignature=signature;
    queueCount.textContent=String(stations.length)+' stations';
    const fragment=document.createDocumentFragment();
    for(const station of stations){const b=document.createElement('button');b.type='button';b.className='radio-queue-item';b.dataset.radioClick='71';b.dataset.radioArg=station.id;
      const img=document.createElement('img');img.alt='';img.loading='lazy';img.src=getStationIdentityThumbnail(station);img.dataset.radioStation=station.id;
      const text=document.createElement('span'),name=document.createElement('strong'),meta=document.createElement('small'),live=document.createElement('small');name.textContent=station.title;meta.textContent=station.freqLabel||station.country||'Radio';live.textContent='Live broadcast';text.append(name,meta,live);b.append(img,text);fragment.append(b);}
    if(!stations.length){const empty=document.createElement('p');empty.textContent=queueKind==='liked'?'Save a station to find it here.':'Your recently played stations will appear here.';fragment.append(empty);}
    queueList.replaceChildren(fragment);
  }
  scene.append(column,library);canvas.prepend(scene);
  // Explore sits directly under the player: Atlas, Voices and Orbit replace the
  // language/country/genre dropdowns as the way to browse 50k stations.
  if(discovery){const explore=document.createElement('section');explore.id='radio-explore';scene.after(explore);discovery.mountCanvas(explore);
    const directoryRefresh=refreshRadioDirectory;refreshRadioDirectory=function(...args){const result=directoryRefresh.apply(this,args);discovery.catalogueChanged();return result;};}rail.hidden=true;rail.style.setProperty('display','none','important');
  const nav=app.querySelector('.solid-sp-mob-nav');
  for(const [button,name,label] of [...nav.querySelectorAll('button')].map((b,i)=>[b,['home','search','library','plus'][i],['Home','Search','Your Library','Create'][i]])){button.innerHTML=icon(name)+`<span>${label}</span>`;button.setAttribute('aria-label',label);}
  const sheet=$('mobile-player-sheet');
  glyph(sheet.querySelector('[data-radio-click="70"]'),'down');glyph(sheet.querySelector('[data-radio-click="82"]'),'more');
  glyph(sheet.querySelector('[data-radio-click="55"]'),'previous');glyph(sheet.querySelector('[data-radio-click="57"]'),'next');glyph(sheet.querySelector('[data-radio-click="84"]'),'heart');glyph($('sheet-surprise'),'surprise');glyph($('sheet-queue'),'queue');
  const feature=sheet.querySelector('.radio-np-feature'),art=feature.querySelector('.radio-mobile-art');
  const artStage=document.createElement('div');artStage.className='radio-now-stage';art.before(artStage);artStage.append(art);
  // Keep the standard Now Playing view for every station. Tuning remains an
  // explicit tool, so an AM station does not unexpectedly change player layouts.
  const sync=()=>{
    renderQueue();discovery?.refresh();
    const station=activeStream;
    // Share exact station identity with Delist/Restore: a display title is not
    // a stable key and duplicate names otherwise hide the About control.
    window.SterlingStreamHealth?.radioStationChanged?.(station);
    $('radio-watch-name').textContent=station?.title||'Select a station';
    $('radio-watch-frequency').textContent=station?.freqLabel||station?.subtitle||'Live radio';
    for(const id of ['sheet-like','sp-mini-like','sp-np-like']){const button=$(id);if(button){const saved=station&&likedStations.some(s=>s.id===station.id);glyph(button,saved?'check':'plus');button.setAttribute('aria-pressed',String(Boolean(saved)));}}
  };
  const originalSync=syncPlayerUI;syncPlayerUI=function(...args){const result=originalSync(...args);sync();return result;};
  const originalLikes=syncLikeIcons;syncLikeIcons=function(...args){const result=originalLikes(...args);sync();return result;};
  // A TV-style menu launches one foreground sheet at a time. Child dialogs
  // continue to own their existing source/settings persistence and focus rules.
  const menu=document.createElement('dialog');menu.id='radio-features-sheet';menu.className='media-settings-dialog radio-features-sheet';menu.setAttribute('aria-labelledby','radio-features-title');
  const menuActions=[['sources','Station sources','library',()=>openRadioSources()],['startup','Default startup station','screen',()=>openStartupModal()],['languages','Bands & languages','search',()=>{closeMobileSheet();loadCategory('all');document.querySelector('.radio-header-chips')?.scrollIntoView({block:'start'});}],['queue','Playing queue','queue',()=>{$('sheet-queue').click();}],['equalizer','Sound equalizer & audio quality','settings',()=>openDspModal()],['sleep','Sleep timer','clock',()=>{document.querySelector('.media-timer-trigger')?.click();}],['tuner','Radio tuner','settings',()=>openMobileTuner()],['extras','Extras: Surprise me, backup, shortcuts','surprise',()=>{initRadioExtras();radioExtras?.open();}],['tools','All Radio tools & themes','settings',()=>openStartupModal()]];
  // Keep the same preference beside Radio's actual mobile Settings entries.
  // It is also present in Extras; both controls use a single saved preference.
  const shortcutSetting=`<label class="mx-preference-toggle media-queue-setting"><span><strong>Show Delist beside Queue</strong><small>Off: Delist remains in About this station</small></span><input type="checkbox" role="switch" data-media-queue-toggle aria-label="Show Delist beside Queue"></label>`;
  menu.innerHTML=`<div class="media-sheet-handle radio-menu-grip" tabindex="0" role="slider" aria-label="Menu height" aria-valuemin="40" aria-valuemax="95" aria-valuenow="72" data-no-swipe></div><header><h2 id="radio-features-title">Your Radio, your way</h2><button type="button" data-menu-close aria-label="Close Radio features">${icon('close')}</button></header>${shortcutSetting}${menuActions.map(([key,label,glyph])=>`<button type="button" data-menu-action="${key}">${icon(glyph)}<span>${label}</span></button>`).join('')}`;document.body.append(menu);
  const syncShortcutSetting=()=>{
    const input=menu.querySelector('[data-media-queue-toggle]');
    if(input)input.checked=radioExtras?.getShowDelistBesideQueue?.()===true;
  };
  menu.addEventListener('change',event=>{
    if(event.target.matches?.('[data-media-queue-toggle]'))
      radioExtras?.setShowDelistBesideQueue?.(event.target.checked);
  });
  window.addEventListener('sterling.media.delist-placement',event=>{
    if(event.detail?.kind==='radio')syncShortcutSetting();
  });
  let menuReturn,menuNav;
  const closeMenu=()=>{if(menu.open)menu.close();};
  menu.addEventListener('close',()=>{if(menuNav){radioNav?.drop(menuNav);menuNav=null;}if(menuReturn?.isConnected)menuReturn.focus({preventScroll:true});});
  menu.addEventListener('click',event=>{if(event.target===menu){const r=menu.getBoundingClientRect();if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)closeMenu();}if(event.target.closest('[data-menu-close]'))closeMenu();const key=event.target.closest('[data-menu-action]')?.dataset.menuAction;if(key){closeMenu();menuActions.find(item=>item[0]===key)?.[3]();}});
  let drag=null,resizeFrame=0,height=72;
  const grip=menu.querySelector('.radio-menu-grip');
  const resize=value=>{height=Math.min(95,Math.max(40,value));if(!resizeFrame)resizeFrame=requestAnimationFrame(()=>{resizeFrame=0;menu.style.setProperty('--media-sheet-height',height+'dvh');grip.setAttribute('aria-valuenow',String(Math.round(height)));});};
  grip.addEventListener('pointerdown',event=>{drag={y:event.clientY,height};grip.setPointerCapture(event.pointerId);});
  grip.addEventListener('pointermove',event=>{if(drag)resize(drag.height+(drag.y-event.clientY)/innerHeight*100);});
  for(const name of ['pointerup','pointercancel','lostpointercapture'])grip.addEventListener(name,event=>{if(name==='pointerup'&&drag&&event.clientY-drag.y>innerHeight*.25)closeMenu();drag=null;});
  grip.addEventListener('keydown',event=>{if(['ArrowUp','ArrowDown','Home','End'].includes(event.key)){event.preventDefault();resize(event.key==='Home'?40:event.key==='End'?95:height+(event.key==='ArrowUp'?10:-10));}});
  radioActions['82']=()=>{closeStartupModal();closeDspModal();initRadioExtras();syncShortcutSetting();if(!menu.open){menuReturn=document.activeElement;resize(72);menu.showModal();menuNav=radioNav?.push(closeMenu);menu.querySelector('button').focus();}};
  window.SterlingSheetSwipe?.register('#radio-features-sheet[open]',closeMenu);
  // Identical icon geometry on transport buttons; the existing play/pause sync
  // retains ownership of state, including buffering, errors and explicit pause.
  glyph(footer.querySelector('[data-radio-click="55"]'),'previous');glyph(footer.querySelector('[data-radio-click="57"]'),'next');glyph(footer.querySelector('[data-radio-click="54"]'),'surprise');
  let wasDesktop=innerWidth>=1024;addEventListener('resize',()=>{const desktop=innerWidth>=1024;if(desktop&&!wasDesktop){queueInputs='';renderQueue();}wasDesktop=desktop;});
  sync();
})();
