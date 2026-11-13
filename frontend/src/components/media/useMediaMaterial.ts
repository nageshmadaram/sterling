import {useCallback, useEffect, useRef, type RefObject} from 'react';

/** Send only presentation tokens into the opaque-origin media sandbox. */
export function useMediaMaterial(frame: RefObject<HTMLIFrameElement | null>) {
  const hasMaterial = useRef(false);
  const send = useCallback(() => {
      const root = document.documentElement;
      const preset = root.dataset.appearance || '';
      const activeMaterial = preset === 'stellar' || preset === 'stellar-dark' || preset === 'sterling-control' || preset === 'sterling-control-dark';
      if (!activeMaterial && !hasMaterial.current) return;
      hasMaterial.current = activeMaterial;
      const tokens: Record<string,string> = {};
      if (activeMaterial) {
        for (const name of ['sm-bg','sm-surface','sm-text','sm-border','text-muted']) {
          const value = getComputedStyle(root).getPropertyValue(`--${name}`).trim();
          if (/^#[0-9a-f]{6}$/i.test(value)) tokens[name] = value;
        }
      }
      frame.current?.contentWindow?.postMessage({type:'sterling.media.material',preset,tokens,font:root.style.getPropertyValue('--app-font'),radius:parseFloat(root.style.getPropertyValue('--appearance-radius'))},'*');
  },[frame]);
  useEffect(() => {
    const ready = (event:MessageEvent) => {
      if (event.source === frame.current?.contentWindow &&
        ['sterling.tv.ready','sterling.radio.ready'].includes(event.data?.type)) send();
    };
    const changed = () => send();
    document.documentElement.addEventListener('sterling-appearance-change',changed);
    window.addEventListener('message',ready);
    send();
    return () => {
      document.documentElement.removeEventListener('sterling-appearance-change',changed);
      window.removeEventListener('message',ready);
    };
  },[frame,send]);
  return send;
}
