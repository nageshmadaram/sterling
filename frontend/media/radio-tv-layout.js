/* Radio uses TV's watch/browse hierarchy without replacing its playback,
   station-source, tuning or owner-scoped preference engines. No polling. */
(()=>{
  const root=document.documentElement;root.classList.add('radio-tv-layout');
  const $=id=>document.getElementById(id);
  // Sterling Glyphs (CSS masks from /media/glyphs.css) for the TV-style radio chrome.
  const glyphs={home:'home',search:'search',library:'layers',plus:'plus',check:'check',down:'chevron-down',close:'close',more:'ellipsis',previous:'skip-previous',next:'skip-next',heart:'heart',queue:'queue',settings:'sliders',clock:'sleep-timer',screen:'tv',surprise:'surprise',volume:'volume'};
  const icon=name=>`<i class="sg sg-${glyphs[name]||glyphs.settings} rtv-glyph" aria-hidden="true"></i>`;
  const glyph=(node,name)=>{if(node)node.innerHTML=icon(name);};
  const app=$('library-app'),canvas=app.querySelector('main.sp-canvas-bg'),workspace=canvas.parentElement;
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
  const queueTabs=document.createElement('div');queueTabs.className='radio-queue-tabs';queueTabs.setAttribute('role','tablist');queueTabs.setAttribute('aria-label','Radio recommendations');
  const queueList=document.createElement('div');queueList.className='radio-queue-items';queueList.id='radio-queue-panel';queueList.setAttribute('role','tabpanel');queueList.setAttribute('aria-live','polite');
  library.append(queueTabs,queueList);let queueKind='suggested',queueSignature='',queueInputs='';
  $('sp-lib-counter').hidden=true;const queueCount=document.createElement('span');library.firstElementChild.append(queueCount);
  // One relatedness engine (media/discovery.js) drives Up next, Next/Previous
  // fallback and the Explore canvas, so suggestions follow the station playing.
  const discovery=window.SterlingDiscovery?.create({kind:'radio',noun:'station',nouns:'stations',
    items:()=>MASTER_POOL,key:s=>s.id,title:s=>s.title,art:s=>getStationIdentityThumbnail(s),
    country:s=>s.country,region:s=>s.region,city:s=>s.city,languages:s=>s.languages,tags:s=>s.tags,pop:s=>s.pop,facet:s=>s.band||s.category||'',
    ensureCountry:iso=>radioCatalog?.loadCountry?.(iso,()=>discovery.catalogueChanged())||Promise.resolve({status:'disabled'}),
    current:()=>activeStream,recent:()=>recentsList,liked:()=>likedStations,
    play:(station,list)=>{radioRowQueue=list&&list.length>1?list:null;playStationById(station.id);if(root.dataset.radioView==='discovery'){loadCategory('all');canvas.scrollTo({top:0,behavior:'smooth'});}}});
  window.radioDiscovery=discovery;
  const smartQueue=document.createElement('div');smartQueue.id='radio-suggested-panel';smartQueue.setAttribute('role','tabpanel');smartQueue.setAttribute('aria-live','polite');library.append(smartQueue);if(discovery)discovery.mountQueue(smartQueue);
  for(const [key,label] of [['suggested','Up next'],['recent','History'],['liked','Liked']]){const b=document.createElement('button');b.type='button';b.textContent=label;b.dataset.queueKind=key;b.setAttribute('role','tab');b.setAttribute('aria-controls',key==='suggested'?'radio-suggested-panel':'radio-queue-panel');b.setAttribute('aria-selected',String(key==='suggested'));b.addEventListener('click',()=>{queueKind=key;renderQueue();});queueTabs.append(b);}
  queueTabs.addEventListener('keydown',event=>{
    if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
    const tabs=[...queueTabs.children],index=tabs.indexOf(document.activeElement);
    if(index<0)return;
    event.preventDefault();
    const next=event.key==='Home'?0:event.key==='End'?tabs.length-1:
      (index+(event.key==='ArrowRight'?1:-1)+tabs.length)%tabs.length;
    tabs[next].focus();queueKind=tabs[next].dataset.queueKind;renderQueue();
  });
  function renderQueue(){
    if(innerWidth<1024)return;
    const smart=Boolean(discovery)&&queueKind==='suggested';smartQueue.hidden=!smart;queueList.hidden=smart;
    for(const b of queueTabs.children) {
      const selected=b.dataset.queueKind===queueKind;
      b.setAttribute('aria-pressed',String(selected));
      b.setAttribute('aria-selected',String(selected));
      b.tabIndex=selected?0:-1;
    }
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
  const sections=canvas.querySelector('.radio-header-chips');if(sections)scene.before(sections);
  // Discovery is a first-class section beside All and Telugu, with the same
  // category navigation, owner-scoped config and back behavior as other chips.
  if(discovery){
    const explore=document.createElement('section');explore.id='radio-explore';scene.after(explore);discovery.mountCanvas(explore);
    for(const prefix of ['sp-chip-','sp-mchip-']){
      const all=$(prefix+'all'),telugu=$(prefix+'te');if(!all||!telugu)continue;
      all.after(telugu);
      const button=telugu.cloneNode(false);button.id=prefix+'discover';button.removeAttribute('data-radio-click');button.removeAttribute('data-radio-arg');button.textContent='Explore';button.setAttribute('aria-pressed','false');
      button.addEventListener('click',()=>loadCategory('discover'));telugu.after(button);
    }
    const bands=mountBandChips;mountBandChips=function(...args){const result=bands.apply(this,args);for(const prefix of ['sp-chip-','sp-mchip-'])$(prefix+'te')?.after($(prefix+'discover'));return result;};
    const category=loadCategory;loadCategory=function(cat,...args){
      const result=category.call(this,cat,...args),on=cat==='discover';
      for(const prefix of ['sp-chip-','sp-mchip-']){const button=$(prefix+'discover');if(button){button.setAttribute('aria-pressed',String(on));button.className=$(prefix+'te').className;}}
      if(on){if(typeof closeMobileSheet==='function')closeMobileSheet();if(typeof closeSwPlayer==='function')closeSwPlayer();root.dataset.radioView='discovery';setHeadings('Explore stations');discovery.renderCanvas();}
      else if(root.dataset.radioView==='discovery'){root.dataset.radioView='library';}
      return result;
    };
    addEventListener('message',event=>{if(event.source===parent&&event.data?.type==='sterling.radio.command'&&event.data.action==='explore')loadCategory('discover');});
    // Contextual Echo sidebar commands share the existing library and browse
    // controllers. Do not construct duplicate lists or change the player.
    addEventListener('message',event=>{
      if(event.source!==parent||event.data?.type!=='sterling.radio.command'||event.data.action!=='section')return;
      const destination=event.data.value;
      if(!['home','search','library','liked'].includes(destination))return;
      // A contextual link should reveal its destination even when Now Playing
      // or the shortwave tuner is currently covering the browsing canvas.
      if(typeof closeMobileSheet==='function')closeMobileSheet();
      if(typeof closeSwPlayer==='function')closeSwPlayer();
      if(destination==='home'){
        if(typeof libraryShell!=='undefined')libraryShell?.hide();
        loadCategory('all');
        return;
      }
      if(typeof libraryShell==='undefined'||!libraryShell)return;
      if(destination==='search')libraryShell.show('search',{focus:true});
      else if(destination==='liked')libraryShell.show('library',{collection:'__liked'});
      else if(destination==='library')libraryShell.show('library');
    });
    let discoverySnapshot=null;
    const directoryRefresh=refreshRadioDirectory;refreshRadioDirectory=function(...args){
      const snapshot=args[0]||radioDirectorySnapshot;
      // The hidden legacy browser must not rebuild its filters, shelves and
      // station grids behind Discover while the catalogue streams in.
      if(appConfig.activeCategory==='discover'&&root.dataset.radioView!=='library'&&!radioSearchQuery.trim()){
        root.dataset.radioView='discovery';
        if(snapshot!==discoverySnapshot){discoverySnapshot=snapshot;discovery.catalogueChanged();}
        return;
      }
      const result=directoryRefresh.apply(this,args);
      if(snapshot!==discoverySnapshot){discoverySnapshot=snapshot;discovery.catalogueChanged();}
      return result;
    };
  }
  rail.hidden=true;rail.style.setProperty('display','none','important');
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
  menu.innerHTML=`<div class="media-sheet-handle radio-menu-grip" tabindex="0" role="slider" aria-label="Menu height" aria-valuemin="40" aria-valuemax="100" aria-valuenow="100" data-no-swipe></div><header><h2 id="radio-features-title">Your Radio, your way</h2><button type="button" data-menu-close aria-label="Close Radio features">${icon('close')}</button></header>${shortcutSetting}${menuActions.map(([key,label,glyph])=>`<button type="button" data-menu-action="${key}">${icon(glyph)}<span>${label}</span></button>`).join('')}`;document.body.append(menu);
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
  let drag=null,resizeFrame=0,height=100;
  const grip=menu.querySelector('.radio-menu-grip');
  const resize=value=>{height=Math.min(100,Math.max(40,value));if(!resizeFrame)resizeFrame=requestAnimationFrame(()=>{resizeFrame=0;menu.style.setProperty('--media-sheet-height',height+'dvh');grip.setAttribute('aria-valuenow',String(Math.round(height)));});};
  grip.addEventListener('pointerdown',event=>{drag={y:event.clientY,height};grip.setPointerCapture(event.pointerId);});
  grip.addEventListener('pointermove',event=>{if(drag)resize(drag.height+(drag.y-event.clientY)/innerHeight*100);});
  for(const name of ['pointerup','pointercancel','lostpointercapture'])grip.addEventListener(name,event=>{if(name==='pointerup'&&drag&&event.clientY-drag.y>innerHeight*.25)closeMenu();drag=null;});
  grip.addEventListener('keydown',event=>{if(['ArrowUp','ArrowDown','Home','End'].includes(event.key)){event.preventDefault();resize(event.key==='Home'?40:event.key==='End'?100:height+(event.key==='ArrowUp'?10:-10));}});
  radioActions['82']=()=>{closeStartupModal();closeDspModal();initRadioExtras();syncShortcutSetting();if(!menu.open){menuReturn=document.activeElement;resize(100);menu.showModal();menuNav=radioNav?.push(closeMenu);menu.querySelector('button').focus();}};
  window.SterlingSheetSwipe?.register('#radio-features-sheet[open]',closeMenu);
  // Identical icon geometry on transport buttons; the existing play/pause sync
  // retains ownership of state, including buffering, errors and explicit pause.
  glyph(footer.querySelector('[data-radio-click="55"]'),'previous');glyph(footer.querySelector('[data-radio-click="57"]'),'next');glyph(footer.querySelector('[data-radio-click="54"]'),'surprise');
  let wasDesktop=innerWidth>=1024;addEventListener('resize',()=>{const desktop=innerWidth>=1024;if(desktop&&!wasDesktop){queueInputs='';renderQueue();}wasDesktop=desktop;});
  sync();
})();
