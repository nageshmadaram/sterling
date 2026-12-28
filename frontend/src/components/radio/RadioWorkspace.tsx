import {readMediaEdition,useMediaEdition} from '../../studio/media/editionBridge';
import {attachMapTileBridge} from '../media/mediaMapTiles';
import {useStartupPending,hasStartupCompleted} from '../StartupCurtain';
import {handleMediaActivity} from '../media/mediaActivityBridge';
import {handleMediaHealth} from '../media/mediaHealthBridge';
import { useTheme } from '../../store/useStore';
import { useProtectedMediaDocument } from '../../hooks/useProtectedMediaDocument';
import { useIcons8Experience } from '../../store/useIcons8Experience';
import { Icons8Loader } from '../icons8/Icons8Loader';
import { normalizeMediaTheme, readMediaCommand, readMediaSuggestionResponse, type MediaCommand, type MediaTheme } from '../media/mediaBridge';
import { useCallback, useEffect, useRef, useState } from 'react';

const RADIO_KEYS = [
  'omnicast_v11_config',
  'omnicast_v11_recents',
  'omnicast_v11_counts',
  'omnicast_v11_liked',
  'omnicast_v11_extras',
] as const;
const ALLOWED_KEYS = new Set<string>(RADIO_KEYS);
const STORAGE_PREFIX = 'sterling.radio.';
const MAX_VALUE_LENGTH = 50_000;
const READY = 'sterling.radio.ready';
const HYDRATE = 'sterling.radio.hydrate';
const SAVE = 'sterling.radio.save';

function readRadioPrefs() {
  const values: Record<string,string> = {};
  for (const key of RADIO_KEYS) {
    try {
      const value = window.localStorage.getItem(STORAGE_PREFIX + key);
      if (value !== null && value.length <= MAX_VALUE_LENGTH) values[key] = value;
    } catch { /* private mode: Radio remains usable without persistence */ }
  }
  return values;
}

/**
 * The Radio document executes inside an opaque-origin iframe, preventing
 * inherited access to SterlingHQ's DOM, auth cookies, Kite API or storage.
 * Only four isolated Radio keys are accepted through the message bridge.
 */
export function RadioWorkspace({onState,onPlayerState,active=true}:{active?:boolean;onState?:(state:{theme:MediaTheme;query:string})=>void;onPlayerState?:(expanded:boolean)=>void}) {
  const stateRef = useRef(onState);
  stateRef.current = onState;
  const playerStateRef=useRef(onPlayerState);
  playerStateRef.current=onPlayerState;
  const commandsRef = useRef<MediaCommand[]>([]);
  const frameRef = useRef<HTMLIFrameElement>(null);
  useMediaEdition('radio',frameRef);
  const activeRef=useRef(active);activeRef.current=active;
  useEffect(()=>attachMapTileBridge(()=>frameRef.current,()=>activeRef.current),[]);
  useEffect(()=>{frameRef.current?.contentWindow?.postMessage({type:'sterling.radio.activate',active},'*');},[active]);
  const hydratedRef = useRef(false);
  const readyRef = useRef(false);
  const paintedRef = useRef(false);
  const [version,setVersion] = useState(0);
  const [failed,setFailed] = useState(false);
  const failedRef=useRef(failed);failedRef.current=failed;
  const [loaded,setLoaded] = useState(false);

  const appearance = useTheme();
  const lightPlayerShell = appearance === 'light';
  const appearanceRef = useRef(appearance); appearanceRef.current=appearance;
  useEffect(()=>{ window.dispatchEvent(new CustomEvent('sterling-radio-command',{detail:{action:'appearance',value:readMediaEdition().edition==='studio'?readMediaEdition().tone:appearance}})); },[appearance]);
  const documentAccess = useProtectedMediaDocument('radio', version);

  // The authenticated host is interactive while this optional media iframe loads.
  // A slow/broken player must never re-lock all SterlingHQ touch controls.
  useStartupPending(false);

  const hydrate = useCallback(() => {
    const frame = frameRef.current;
    if (!frame?.contentWindow || hydratedRef.current) return;
    frame.contentWindow.postMessage({type:HYDRATE,hostHeader:true,studio:readMediaEdition(),...(!activeRef.current?{active:false}:{}),appearance:readMediaEdition().edition==='studio'?readMediaEdition().tone:appearanceRef.current,values:readRadioPrefs(),icons8:useIcons8Experience.getState().options}, '*');
    hydratedRef.current = true;
  },[]);

  useEffect(() => {
    const onIcons8 = (event: Event) => {
      const options = (event as CustomEvent).detail;
      frameRef.current?.contentWindow?.postMessage({type:'sterling.radio.command',action:'icons8',options},'*');
    };
    window.addEventListener('sterling-icons8-updated', onIcons8);
    return () => window.removeEventListener('sterling-icons8-updated', onIcons8);
  },[]);

  useEffect(() => {
    const onMessage = (event:MessageEvent) => {
      const frame = frameRef.current;
      if (!frame || event.source !== frame.contentWindow || event.origin !== 'null') return;
      if(handleMediaHealth('radio',event.data,frame.contentWindow!)||handleMediaActivity('radio',event.data))return;
      const message = event.data;
      if (!message || typeof message !== 'object') return;
      if (message.type === READY) {
        readyRef.current = true;
        hydrate();
        frame.contentWindow?.postMessage({type:'sterling.radio.ack'}, '*');
        commandsRef.current.splice(0).forEach(command => frame.contentWindow?.postMessage({type:'sterling.radio.command',...command},'*'));
      } else if (message.type === 'sterling.radio.painted') {
        paintedRef.current=true;setLoaded(true);setFailed(false);
      } else if (message.type === 'sterling.radio.suggestions') {
        const response=readMediaSuggestionResponse(message);
        if(response)window.dispatchEvent(new CustomEvent('sterling-radio-suggestions',{detail:response}));
      } else if (message.type === 'sterling.radio.state') {
        const theme = normalizeMediaTheme(message.theme);
        if (theme && typeof message.query === 'string' && message.query.length <= 200)
          stateRef.current?.({theme,query:message.query});
      } else if(message.type === 'sterling.radio.nav') {
        // How many in-app steps Back can undo (media/nav-stack.js); the page owns the steps.
        if(Number.isInteger(message.depth)&&message.depth>=0&&message.depth<=50)window.dispatchEvent(new CustomEvent('sterling-radio-nav',{detail:message.depth}));
      } else if(message.type === 'sterling.radio.player-state') {
        if(typeof message.expanded==='boolean')playerStateRef.current?.(message.expanded);
      } else if (message.type === 'sterling.radio.focus-search') {
        window.dispatchEvent(new Event('sterling-radio-focus-search'));
      } else if (message.type === SAVE && hydratedRef.current) {
        if (!ALLOWED_KEYS.has(message.key) ||
          (message.value !== null &&
            (typeof message.value !== 'string' || message.value.length > MAX_VALUE_LENGTH))) return;
        try {
          if (message.value === null) window.localStorage.removeItem(STORAGE_PREFIX + message.key);
          else window.localStorage.setItem(STORAGE_PREFIX + message.key, message.value);
        } catch { /* memory-only Radio session if storage unavailable */ }
      }
    };
    window.addEventListener('message',onMessage);
    // Same-owner preference reconciliation must not interrupt an active stream.
    const refreshPreferences=(event:Event)=>{
      const ownerChanged=(event as CustomEvent<{ownerChanged?:boolean}>).detail?.ownerChanged===true;
      if(!ownerChanged&&!failedRef.current)return;
      hydratedRef.current=false;readyRef.current=false;paintedRef.current=false;setLoaded(false);setVersion(n=>n+1);
    };
    window.addEventListener('sterling-preferences-hydrated',refreshPreferences);

    return () => {window.removeEventListener('message',onMessage);window.removeEventListener('sterling-preferences-hydrated',refreshPreferences);};
  },[version,hydrate]);

  useEffect(() => {
    const reload=() => {hydratedRef.current=false;readyRef.current=false;paintedRef.current=false;setLoaded(false);setFailed(false);setVersion(n=>n+1);};
    const command=(event:Event) => {
      const message=readMediaCommand('radio',(event as CustomEvent).detail);
      if(!message)return;
      if(readyRef.current)frameRef.current?.contentWindow?.postMessage({type:'sterling.radio.command',...message},'*');
      else {commandsRef.current=commandsRef.current.filter(item=>item.action!==message.action);commandsRef.current.push(message);}
    };
    window.addEventListener('sterling-radio-command',command);
    window.addEventListener('sterling-radio-reload',reload);
    return () => {window.removeEventListener('sterling-radio-reload',reload);window.removeEventListener('sterling-radio-command',command);};
  },[]);

  useEffect(()=>{if(!active||paintedRef.current)return;const timer=window.setTimeout(()=>{if(!paintedRef.current)setFailed(true);},15000);return()=>window.clearTimeout(timer);},[active,version]);

  return <section aria-label="SterlingHQ Radio workspace" data-testid="sterling-radio-workspace" aria-busy={!loaded&&!failed&&!documentAccess.error}
    style={{position:'relative',display:'flex',flex:1,minWidth:0,minHeight:0,overflow:'hidden',background:lightPlayerShell ? '#f7f9fc' : '#101923'}}>
    {active&&!loaded&&!failed&&!documentAccess.error&&hasStartupCompleted()&&<div role="status" aria-label="Opening player" style={{position:'absolute',inset:0,zIndex:2,pointerEvents:'none',display:'grid',placeItems:'center',background:lightPlayerShell?'#f7f9fc':'#101923'}}><Icons8Loader workspace="radio" random={true} size="medium" text="Connecting to broadcast spectrum…" /></div>}
    {(failed || documentAccess.error) && <div role="alert" style={{position:'absolute',inset:0,display:'grid',placeItems:'center',zIndex:3,background:lightPlayerShell ? '#f7f9fc' : '#101923',color:lightPlayerShell ? '#151b26' : '#fff'}}>
      <div><p>{documentAccess.error || 'Radio could not load. Check network access or retry.'}</p>
        <button type="button" onClick={() => {hydratedRef.current=false;readyRef.current=false;paintedRef.current=false;setLoaded(false);setFailed(false);setVersion(n=>n+1);}}>Retry Radio</button>
      </div>
    </div>}
    {documentAccess.url && <iframe key={version} ref={frameRef}
      title="SterlingHQ Radio player" data-testid="sterling-radio-frame"
      src={documentAccess.url}
      sandbox="allow-scripts allow-forms allow-downloads allow-presentation allow-popups allow-popups-to-escape-sandbox"
      referrerPolicy="no-referrer"
      allow="autoplay; encrypted-media" loading="eager"
      onLoad={()=>{hydrate();}}
      onError={() => setFailed(true)}
      style={{border:0,width:'100%',height:'100%',flex:1,minWidth:0,minHeight:0,background:lightPlayerShell ? '#f7f9fc' : '#101923'}} />}
  </section>;
}
