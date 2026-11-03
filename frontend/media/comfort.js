/* Shared, session-only listening comfort. Never changes saved sound settings. */
(() => {
  function mount() {
    const reduced = matchMedia('(prefers-reduced-motion: reduce)');
    let deadline = 0, timer = null, returnFocus = null;
    const triggers = new Set();
    const announcement = document.createElement('div');
    announcement.className = 'media-announcement';
    announcement.setAttribute('role', 'status');
    const connection = document.createElement('div');
    connection.className = 'media-connection';
    connection.setAttribute('role', 'status');
    connection.innerHTML = '<span>You’re offline · Your saved channels are still here</span><button type="button" aria-label="Dismiss offline notice">✕</button>';
    connection.querySelector('button').addEventListener('click',()=>{connection.hidden=true;});
    let connectionDrag = null;
    connection.addEventListener('pointerdown',event=>{if(event.target.closest('button'))return;connectionDrag={id:event.pointerId,x:event.clientX,y:event.clientY};connection.setPointerCapture(event.pointerId);});
    connection.addEventListener('pointerup',event=>{
      if(connectionDrag?.id!==event.pointerId)return;
      if(Math.abs(event.clientX-connectionDrag.x)>64||connectionDrag.y-event.clientY>48)connection.hidden=true;
      connectionDrag=null;
    });
    connection.addEventListener('pointercancel',()=>{connectionDrag=null;});
    const dialog = document.createElement('dialog');
    dialog.className = 'media-comfort';
    dialog.setAttribute('aria-labelledby', 'media-comfort-title');
    dialog.innerHTML = `<div class="media-comfort-handle" data-no-swipe role="slider" tabindex="0" aria-label="Wind down window height" aria-valuemin="40" aria-valuemax="95" aria-valuenow="72"></div><header><div><small>MAKE YOURSELF COMFORTABLE</small><h2 id="media-comfort-title">Wind down</h2></div><button type="button" data-close aria-label="Close sleep timer">✕</button></header><p>Keep listening or watching. We’ll pause playback when your timer ends.</p><div class="media-timer-options">${[15,30,45,60,90].map(n=>`<button type="button" data-minutes="${n}">${n}<small>minutes</small></button>`).join('')}</div><p class="media-timer-status" role="status"></p><button type="button" class="media-timer-cancel">Cancel timer</button><small class="media-comfort-note">For this session only. Keep this tab open.</small>`;
    document.body.append(connection, announcement, dialog);
    const grip=dialog.querySelector('.media-comfort-handle');
    let comfortHeight=72,drag=null,frame=0;
    const resize=percent=>{
      comfortHeight=Math.max(40,Math.min(95,Math.round(percent)));
      if(frame)return;
      frame=requestAnimationFrame(()=>{
        frame=0;dialog.style.setProperty('--media-sheet-height',comfortHeight+'dvh');
        grip.setAttribute('aria-valuenow',String(comfortHeight));
      });
    };
    const resetSize=()=>{comfortHeight=72;dialog.style.setProperty('--media-sheet-height','72dvh');grip.setAttribute('aria-valuenow','72');};
    grip.addEventListener('pointerdown',e=>{
      if(e.pointerType==='mouse'&&e.button!==0)return;
      drag={id:e.pointerId,y:e.clientY,height:comfortHeight};
      grip.setPointerCapture(e.pointerId);
    });
    grip.addEventListener('pointermove',e=>{if(drag?.id===e.pointerId)resize(drag.height+(drag.y-e.clientY)/innerHeight*100);});
    grip.addEventListener('pointerup',event=>{if(drag?.id===event.pointerId&&event.clientY-drag.y>innerHeight*.25)close();drag=null;});
    for(const type of ['pointercancel','lostpointercapture'])grip.addEventListener(type,()=>{drag=null;});
    grip.addEventListener('keydown',e=>{
      if(!['ArrowUp','ArrowDown','Home','End'].includes(e.key))return;
      e.preventDefault();resize(e.key==='Home'?40:e.key==='End'?95:comfortHeight+(e.key==='ArrowUp'?10:-10));
    });
    grip.addEventListener('dblclick',()=>resize(comfortHeight<90?95:72));
    resetSize();
    let announcementTimeout;
    function announce(text) {
      announcement.textContent = text;
      announcement.classList.add('media-announcement-visible');
      clearTimeout(announcementTimeout);
      announcementTimeout = setTimeout(()=>announcement.classList.remove('media-announcement-visible'),4000);
    }
    function connectionChanged() {
      connection.hidden = navigator.onLine !== false;
    }
    connectionChanged();
    window.addEventListener('offline', connectionChanged);
    window.addEventListener('online', ()=>{connectionChanged();announce('Back online · Ready when you are');});
    function refresh() {
      if (deadline && Date.now() >= deadline) {
        deadline = 0;
        clearTimeout(timer); timer = null;
        // The Radio owner sets its explicit pause guard before pausing audio.
        window.dispatchEvent(new Event('sterling-media-sleep'));
        document.querySelectorAll('audio,video').forEach(media=>media.pause());
        announce('Sleep timer finished · Playback paused');
      }
      const minutes = deadline ? Math.max(1,Math.ceil((deadline-Date.now())/60000)) : 0;
      clearTimeout(timer); timer=null;
      if(deadline)timer=setTimeout(refresh,Math.max(1,(deadline-Date.now())-(minutes-1)*60000));
      for (const button of triggers) {
        if(!button.isConnected){triggers.delete(button);continue;}
        const count=button.querySelector('.media-timer-count');
        const label=minutes ? `${minutes}m` : '';
        if(count.textContent!==label)count.textContent=label;
        count.hidden=!minutes;
        button.setAttribute('aria-label',minutes?`Sleep timer: ${minutes} minutes remaining`:'Set sleep timer');
        button.classList.toggle('media-timer-active',Boolean(deadline));
      }
      const status=dialog.querySelector('.media-timer-status');
      const label=minutes ? `Pausing in ${minutes} minute${minutes===1?'':'s'}` : 'No timer set';
      if(status.textContent!==label)status.textContent=label;
      dialog.querySelector('.media-timer-cancel').hidden = !deadline;
    }
    function close() { dialog.style.transform = ''; if(dialog.open)dialog.close(); }
    // The common swipe handler also invokes native dialog.close(): restore focus
    // for both gestures and explicit close buttons.
    dialog.addEventListener('close',()=>{if(returnFocus?.isConnected)returnFocus.focus({preventScroll:true});});
    dialog.addEventListener('click',event=>{
      const choice = event.target.closest('[data-minutes]');
      if (choice) {
        deadline = Date.now()+Number(choice.dataset.minutes)*60000;
        clearTimeout(timer);
        refresh(); close(); announce(`Sleep timer set · ${choice.dataset.minutes} minutes`);
      } else if(event.target.closest('.media-timer-cancel')) {
        deadline = 0; clearTimeout(timer); timer = null;
        refresh(); close(); announce('Sleep timer cancelled');
      } else if(event.target.closest('[data-close]') || (event.target===dialog && (()=>{const r=dialog.getBoundingClientRect();return event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom;})())) close();
    });
    dialog.addEventListener('keydown',event=>event.stopPropagation());
    dialog.addEventListener('cancel',event=>{event.preventDefault();close();});
    // The previous channel/station lives in a separate, spaced controls row.
    // Measure its *icon*, not the button or an assumed grid column: that keeps
    // Wind down directly below it for every viewport, theme and timer state.
    const alignedTimers = [];
    let alignmentFrame = 0;
    function alignWindDown() {
      alignmentFrame = 0;
      for (const {button,container,previous} of alignedTimers) {
        if (!button.isConnected || !previous.isConnected) continue;
        const icon = previous.querySelector('svg,i') || previous;
        const target = icon.getBoundingClientRect();
        const origin = container.getBoundingClientRect();
        if (!target.width || !origin.width) continue; // closed player; remeasure on open
        button.style.setProperty('--media-timer-anchor-x',
          (target.left + target.width / 2 - origin.left) + 'px');
      }
    }
    function requestAlignment() {
      if (!alignmentFrame) alignmentFrame = requestAnimationFrame(alignWindDown);
    }
    const alignmentResizeObserver = typeof ResizeObserver === 'function'
      ? new ResizeObserver(requestAlignment) : null;
    const alignmentMutationObserver = new MutationObserver(requestAlignment);
    for (const target of [document.documentElement,document.body,
      document.querySelector('#mobile-player-sheet'),document.querySelector('#tv-now-playing')]) {
      if (target) alignmentMutationObserver.observe(target,{attributes:true,attributeFilter:['class']});
    }
    window.addEventListener('resize',requestAlignment);
    window.visualViewport?.addEventListener?.('resize',requestAlignment);
    // One gesture owner: media/sheet-swipe.js handles mobile drag-dismiss.
    function attach(container) {
      if(!container || container.querySelector('.media-timer-trigger'))return;
      const button=document.createElement('button');button.type='button';button.className='media-timer-trigger';button.title='Sleep timer';
      const isI8=document.documentElement.getAttribute('data-icons8')==='true';
      const timerSvg=isI8
        ? '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>'
        : '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>';
      button.innerHTML=`<svg class="media-timer-icon" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${timerSvg}</svg><span class="media-timer-count" hidden></span>`;
      triggers.add(button);button.addEventListener('click',()=>{returnFocus=button;refresh();resetSize();dialog.showModal();});
      container.append(button);
      const previous = container.closest('.radio-np-actions')
        ? document.querySelector('#mobile-player-sheet .radio-np-controls [data-radio-click="55"]')
        : container.closest('.tm-now-footer')
          ? document.querySelector('#tv-now-playing .tm-now-controls [data-tm-action="previous"]')
          : null;
      if (previous) {
        button.dataset.mediaAlign = 'previous';
        container.style.position = 'relative';
        alignedTimers.push({button,container,previous});
        for (const element of [container,container.parentElement,previous,previous.parentElement])
          if (element) alignmentResizeObserver?.observe(element);
        alignWindDown();
        requestAlignment();
      }
      refresh();
    }
    attach(document.querySelector('#mobile-player-sheet .radio-np-actions>div'));
    attach(document.querySelector('.tm-now-footer>div'));
    // SW/AM is constructed lazily. Observe only direct body additions.
    const receiverObserver=new MutationObserver(()=>attach(document.querySelector('#sw-player-window header')));
    receiverObserver.observe(document.body,{childList:true});
    window.addEventListener('pagehide',event=>{
      if(event.persisted)return; // Preserve timers when the browser caches the page.
      receiverObserver.disconnect();clearTimeout(timer);clearTimeout(announcementTimeout);
      alignmentResizeObserver?.disconnect();
      alignmentMutationObserver.disconnect();
      window.removeEventListener('resize',requestAlignment);
      window.visualViewport?.removeEventListener?.('resize',requestAlignment);
      if (alignmentFrame) cancelAnimationFrame(alignmentFrame);
    });
    document.addEventListener('visibilitychange',()=>{refresh();requestAlignment();});
    window.addEventListener('pageshow',()=>{refresh();requestAlignment();});
    document.addEventListener('pointerdown',event=>{
      if(reduced.matches || event.pointerType==='mouse')return;
      const button=event.target.closest('button');
      if(!button || button.disabled || !button.animate)return;
      button.animate([{scale:'1'},{scale:'.95'},{scale:'1'}],{duration:180,easing:'ease-out'});
    },{passive:true});
    // After ten seconds without mouse movement during playback, hide the
    // pointer; reveal it immediately on movement, focus or touch.
    let cursorTimer=null;
    const hasActivePlayback=()=>Array.from(document.querySelectorAll('audio,video'))
      .some(media=>!media.paused&&!media.ended);
    const cursorAwake=()=>{
      document.documentElement.classList.remove('media-cursor-idle');
      clearTimeout(cursorTimer);cursorTimer=null;
      if(hasActivePlayback())cursorTimer=setTimeout(()=>{
        if(hasActivePlayback()&&!document.hidden)
          document.documentElement.classList.add('media-cursor-idle');
      },10000);
    };
    document.addEventListener('play',cursorAwake,true);
    document.addEventListener('pause',cursorAwake,true);
    document.addEventListener('ended',cursorAwake,true);
    document.addEventListener('pointermove',event=>{
      if(event.pointerType==='mouse')cursorAwake();
    },{passive:true});
    document.addEventListener('pointerdown',cursorAwake,{passive:true});
    document.addEventListener('focusin',cursorAwake);
    window.addEventListener('pagehide',()=>clearTimeout(cursorTimer));
    refresh();
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',mount,{once:true});else mount();
})();
