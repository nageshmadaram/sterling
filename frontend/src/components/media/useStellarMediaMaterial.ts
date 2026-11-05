import {useCallback,useEffect,useRef,type RefObject} from 'react';
import { STELLAR_DARK_TOKENS, STELLAR_LIGHT_TOKENS } from '../../styles/stellarTheme';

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
      // Use the exact first-party token dictionary: no dependency on CSSOM
      // initialization timing during iframe boot, hydration, or hot reload.
      const palette=preset==='stellar'?STELLAR_LIGHT_TOKENS:STELLAR_DARK_TOKENS;
      const mapped={
        'stellar-bg':palette['bg-base'],
        'stellar-surface':palette['bg-card'],
        'stellar-text':palette['text-primary'],
        'stellar-border':palette['border-default'],
        'stellar-muted':palette['text-muted'],
      };
      for(const [name,color] of Object.entries(mapped)){
        if(!/^#[0-9a-f]{6}$/i.test(color))return;
        tokens[name]=color;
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
