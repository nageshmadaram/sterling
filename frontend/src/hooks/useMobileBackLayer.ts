import {useEffect,useRef} from 'react';
type Layer={id:string;close:()=>void|boolean;previous:unknown;dismissOnHome:boolean};
const layers:Layer[]=[];
let sequence=0;
if(typeof window!=='undefined')window.addEventListener('sterling-home',()=>{
 // Home dismisses every registered mobile overlay (search, order ticket, profile,
 // drawer, chart, etc.), not only the layer that happens to be on top.
 for(const layer of [...layers].reverse()) if(layer.dismissOnHome) layer.close();
});
if(typeof window!=='undefined')window.addEventListener('popstate',()=>{
 const layer=layers[layers.length-1];if(!layer||history.state?.sterlingLayer===layer.id)return;
 layers.pop();
 // A guarded form can decline dismissal. Keep its Back layer registered so
 // a second Back press cannot silently navigate past an unsaved draft.
 if(layer.close()===false){layers.push(layer);history.pushState({...history.state,sterlingLayer:layer.id},'');}
});
/** Back dismisses the top UI layer. Root route boundaries opt out of the
 * sterling-home overlay broadcast to prevent recursive SPA navigation. */
export function useMobileBackLayer(active:boolean,onClose:()=>void|boolean,name:string,dismissOnHome=true){
 const closeRef=useRef(onClose);closeRef.current=onClose;
 useEffect(()=>{
  // Stellar uses a 960px mobile drawer; 901–960px tablets must retain
  // the Back layer instead of navigating out of the authenticated shell.
  if(!active||window.innerWidth>960)return;
  const layer:Layer={id:`${name}:${++sequence}`,close:()=>closeRef.current(),previous:history.state,dismissOnHome};
  layers.push(layer);history.pushState({...history.state,sterlingLayer:layer.id},'');
  return()=>{const index=layers.indexOf(layer);if(index>=0){const above=layers[index+1];if(above && (above.previous as {sterlingLayer?:string}|null)?.sterlingLayer===layer.id)above.previous=layer.previous;layers.splice(index,1);}if(history.state?.sterlingLayer===layer.id)history.replaceState(layer.previous,'');};
 },[active,name,dismissOnHome]);
}
