/* Minimal activity status for safe host updates; no station metadata crosses here. */
(()=>{
 let timer,lastScroll=0;
 function send(interacted=false){
  const media=document.querySelector('#video-player,#audio-engine');if(!media)return;
  const kind=media.tagName==='VIDEO'?'tv':'radio';
  const focused=document.activeElement;
  const editing=Boolean(focused?.closest?.('input,textarea,select,[contenteditable=true]'));
  const blocked=editing||[...document.querySelectorAll('dialog[open],[role=dialog][aria-modal=true]')].some(el=>el.getBoundingClientRect().width>0);
  const playing=!media.paused&&!media.ended;

  parent.postMessage({type:'sterling.media.activity',kind,playing,blocked,interacted},'*');
 }
 const boot=()=>{for(const type of ['play','pause','ended','focusin','focusout','close'])document.addEventListener(type,()=>setTimeout(()=>send(),0),true);
  for(const type of ['pointerdown','keydown','input'])document.addEventListener(type,()=>send(true),{capture:true,passive:true});
  document.addEventListener('scroll',()=>{const now=performance.now();if(now-lastScroll<500)return;lastScroll=now;send(true);},{capture:true,passive:true});
  timer=setInterval(()=>send(),2000);send();};
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot,{once:true});else boot();
 addEventListener('pagehide',()=>clearInterval(timer));
})();
