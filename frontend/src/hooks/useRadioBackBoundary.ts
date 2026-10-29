import {useEffect,useRef} from 'react';

/**
 * Contain Android/browser Back inside Echo rather than unwinding the previous
 * Space/TV workspace route. Explicit workspace navigation remains unaffected.
 *
 * A history marker is placed BELOW ordinary mobile overlays. The popstate
 * listener ignores steps still within this boundary, so nested search, Library
 * and Now Playing layers retain their existing one-step Back semantics.
 */
export function useRadioBackBoundary(active:boolean,onBack:()=>void){
  const backRef=useRef(onBack);
  backRef.current=onBack;
  useEffect(()=>{
    if(!active || window.innerWidth>1023)return;
    const token='echo:'+Math.random().toString(36).slice(2);
    const url=window.location.href;
    const marker='sterlingEchoBoundary';
    const state=window.history.state;
    const base=state&&typeof state==='object'&&!Array.isArray(state)?state:{};
    window.history.pushState({...base,[marker]:token},'',url);
    const onPop=(event:PopStateEvent)=>{
      // Existing history layers pushed inside Echo inherit this marker.
      // Let the layer owner close exactly one overlay/inner view.
      if(window.history.state?.[marker]===token)return;
      // Browser history would otherwise leave /radio for /tv (or another
      // previously selected workspace). Restore the Echo URL synchronously
      // before the outer workspace router processes popstate.
      event.stopImmediatePropagation();
      const previous=window.history.state;
      const safe=previous&&typeof previous==='object'&&!Array.isArray(previous)?previous:{};
      window.history.pushState({...safe,[marker]:token},'',url);
      backRef.current();
    };
    window.addEventListener('popstate',onPop,true);
    return()=>{
      window.removeEventListener('popstate',onPop,true);
      // Do not leave an active Echo marker on subsequent workspace entries.
      if(window.history.state?.[marker]===token){
        const clean={...window.history.state};
        delete clean[marker];
        window.history.replaceState(clean,'');
      }
    };
  },[active]);
}
