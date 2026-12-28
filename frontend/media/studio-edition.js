/* Appearance-only extension of the existing opaque protected-player bridge. */
(()=>{
 const kind=location.pathname.includes('/radio/')?'radio':'tv';
 let revision=-1,hydrated=false;
 const valid=value=>value&&typeof value==='object'&&!Array.isArray(value)&&
   (value.edition==='current'||value.edition==='studio')&&
   (value.tone==='light'||value.tone==='dark')&&typeof value.reducedMotion==='boolean'&&
   Number.isSafeInteger(value.revision)&&value.revision>=0&&
   (value.layoutWidth===undefined||(Number.isInteger(value.layoutWidth)&&value.layoutWidth>=1&&value.layoutWidth<=16384));
 function apply(value){
  if(!valid(value)||value.revision<revision)return;
  if(!document.body){addEventListener('DOMContentLoaded',()=>apply(value),{once:true});return;}
  revision=value.revision;
  const root=document.body;
  if(value.edition==='studio'){
   root.dataset.studioPreview='v1';root.dataset.edition='studio';root.dataset.tone=value.tone;
   root.dataset.studioWorkspace=kind;root.dataset.motion=value.reducedMotion?'off':'system';
   const width=value.layoutWidth||innerWidth;
   root.dataset.studioSize=width<=700?'phone':width<=920?'tablet':'desktop';
  }else{
   delete root.dataset.studioPreview;delete root.dataset.edition;delete root.dataset.tone;delete root.dataset.studioWorkspace;delete root.dataset.studioSize;delete root.dataset.motion;
  }
  // No replacement of media, library, canvas, queue or event delegation nodes.
  dispatchEvent(new CustomEvent('sterling-media-edition',{detail:{...value}}));
 }
 addEventListener('message',event=>{
  if(event.source!==parent||parent===window)return;
  const data=event.data;
  if(!data||typeof data!=='object')return;
  if(data.type===`sterling.${kind}.hydrate`){
   if(!hydrated){hydrated=true;apply(data.studio===undefined?{edition:'current',tone:'dark',reducedMotion:false,revision:0}:data.studio);}
   else if(data.studio!==undefined)apply(data.studio);
  }else if(data.type===`sterling.${kind}.edition`)apply(data.studio);
 });
})();
