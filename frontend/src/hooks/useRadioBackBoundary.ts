import {useEffect,useRef} from 'react';

export type MediaBackMode = 'radio' | 'tv';

/**
 * The native phone Back button must never switch between TV and Echo just
 * because the user visited the other workspace earlier.
 *
 * Keep one history boundary BELOW the current mode's Search, Library, and
 * Now Playing layers. A nested layer carries this boundary marker, so Back
 * still closes it normally. Crossing an older mode's history entry is
 * intercepted before React's workspace router processes popstate.
 *
 * Only mobile Back is contained. The workspace switcher explicitly navigates.
 */
export function useMediaBackBoundary(kind:MediaBackMode|null,onBack:()=>void){
  const backRef=useRef(onBack);
  backRef.current=onBack;
  useEffect(()=>{
    if(!kind||window.innerWidth>1023)return;
    const marker='sterlingMediaBoundary';
    const token=kind+':'+Math.random().toString(36).slice(2);
    const url=window.location.href;
    const state=window.history.state;
    const base:Record<string,unknown>=
      state&&typeof state==='object'&&!Array.isArray(state)?{...state}:{};
    // Do not attach to a different mode's overlay or root boundary.
    delete base.sterlingLayer;
    delete base.sterlingEchoBoundary;
    delete base[marker];
    window.history.pushState({...base,[marker]:token},'',url);

    const onPop=(event:PopStateEvent)=>{
      // An in-mode Back step pops to an entry containing this same marker:
      // let the existing mobile overlay or media nav stack handle that step.
      if(window.history.state?.[marker]===token&&window.location.href===url)return;

      // An older /tv or /radio entry (or a previous Spectrum mode) is NOT
      // the destination of Back. Re-arm the current mode synchronously,
      // before WorkspaceRouter's popstate listener sees the old route.
      event.stopImmediatePropagation();
      window.history.pushState({...base,[marker]:token},'',url);
      backRef.current();
    };
    window.addEventListener('popstate',onPop,true);
    return()=>{
      window.removeEventListener('popstate',onPop,true);
      if(window.history.state?.[marker]===token){
        const clean={...window.history.state};
        delete clean[marker];
        window.history.replaceState(clean,'');
      }
    };
  },[kind]);
}

/** Backwards-compatible alias for existing Echo-only callers/tests. */
export function useRadioBackBoundary(active:boolean,onBack:()=>void){
  useMediaBackBoundary(active?'radio':null,onBack);
}
