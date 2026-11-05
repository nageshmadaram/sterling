import {useCallback,useEffect,useRef,type RefObject} from 'react';

/**
 * First-party, presentation-only material bridge into the opaque-origin
 * Space/Echo iframe. It never reads broker credentials, controls the stream,
 * changes the workspace's permissions, or relaxes sandbox restrictions.
 */
export function useStellarMediaMaterial(frame: RefObject<HTMLIFrameElement | null>) {
  const previouslySelected=useRef(false);
  const send=useCallback(()=>{
    const root=document.documentElement;
    const preset=root.dataset.appearance || '';
    const stellar=preset==='stellar'||preset==='stellar-dark';
    if(!stellar&&!previouslySelected.current)return;
    previouslySelected.current=stellar;

    const tokens:Record<string,string>={};
    if(stellar){
      const css=getComputedStyle(root);
      const mappings={
        'stellar-bg':'--bg-base',
        'stellar-surface':'--bg-card',
        'stellar-text':'--text-primary',
        'stellar-border':'--border-default',
        'stellar-muted':'--text-muted',
      } as const;
      for(const [target,source] of Object.entries(mappings)){
        const color=css.getPropertyValue(source).trim();
        // Fail closed if a token is absent or not a literal six-digit colour.
        if(!/^#[0-9a-f]{6}$/i.test(color))return;
        tokens[target]=color;
      }
    }

    frame.current?.contentWindow?.postMessage({
      type:'sterling.media.material',
      preset:stellar?preset:'default',
      tokens,
      font:root.style.getPropertyValue('--app-font'),
      radius:parseFloat(root.style.getPropertyValue('--appearance-radius')),
    },'*');
  },[frame]);

  useEffect(()=>{
    const onReady=(event:MessageEvent)=>{
      if(event.source===frame.current?.contentWindow &&
         (event.data?.type==='sterling.radio.ready'||event.data?.type==='sterling.tv.ready'))send();
    };
    document.documentElement.addEventListener('sterling-appearance-change',send);
    window.addEventListener('message',onReady);
    send();
    return()=>{
      document.documentElement.removeEventListener('sterling-appearance-change',send);
      window.removeEventListener('message',onReady);
    };
  },[frame,send]);
  return send;
}
