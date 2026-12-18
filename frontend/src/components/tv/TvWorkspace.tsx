import {readMediaEdition,useMediaEdition} from '../../studio/media/editionBridge';
import {attachMapTileBridge} from '../media/mediaMapTiles';
import {useStartupPending,hasStartupCompleted} from '../StartupCurtain';
import {handleMediaActivity} from '../media/mediaActivityBridge';
import {handleMediaHealth} from '../media/mediaHealthBridge';
import { useTheme } from '../../store/useStore';
import { useProtectedMediaDocument } from '../../hooks/useProtectedMediaDocument';
import { useIcons8Experience } from '../../store/useIcons8Experience';
import { Icons8Loader } from '../icons8/Icons8Loader';
import { normalizeMediaTheme, readMediaCommand, readMediaSuggestionResponse, type MediaTheme } from '../media/mediaBridge';
import React, { useCallback, useEffect, useRef, useState } from 'react';

/**
 * IPTV runs in an opaque-origin sandbox. The TV application's inline player
 * scripts and third-party playlists MUST NOT share SterlingHQ's origin/storage,
 * auth cookies, bearer tokens, broker APIs, or DOM.
 *
 * Only the explicitly allowlisted TV preferences cross the boundary; messages are accepted
 * exclusively from the mounted frame and contain no trading information.
 */
export const TV_STORAGE_KEYS = [
  'streamos_sources_v14',
  'streamos_source_mode_v14',
  'streamos_favs_v14',
  'streamos_stats_v14',
  'streamos_history_v14',
  'streamos_startup_channel_v14',
  'streamos_theme_v14',
  'streamos_ui_v14',
  'streamos_extras_v14',
  'streamos_sub_style_v14',
] as const;
type TvKey = (typeof TV_STORAGE_KEYS)[number];

const MESSAGE_READY = 'sterling.tv.ready';
const MESSAGE_HYDRATE = 'sterling.tv.hydrate';
const MESSAGE_SAVE = 'sterling.tv.save';
const STORAGE_PREFIX = 'sterling.tv.';
const MAX_VALUE_LENGTH = 500_000;
const ALLOWED_KEYS = new Set<string>(TV_STORAGE_KEYS);

function readTvPreferences(): Partial<Record<TvKey, string>> {
  const values: Partial<Record<TvKey, string>> = {};
  for (const key of TV_STORAGE_KEYS) {
    try {
      const value = window.localStorage.getItem(STORAGE_PREFIX + key);
      // Legacy migration runs only in the owner-aware preference service.
      if (value && value.length <= MAX_VALUE_LENGTH && new Blob([value]).size <= MAX_VALUE_LENGTH) values[key] = value;
    } catch { /* storage can be unavailable in a private browser */ }
  }
  return values;
}

export type TvHeaderState = {theme:MediaTheme;query:string};
export function TvWorkspace({onState,onPlayerState,active=true}:{active?:boolean;onState?:(value:TvHeaderState)=>void;onPlayerState?:(expanded:boolean)=>void} = {}) {
  const ref = useRef<HTMLIFrameElement>(null);
  useMediaEdition('tv',ref);
  const activeRef=useRef(active);activeRef.current=active;
  useEffect(()=>attachMapTileBridge(()=>ref.current,()=>activeRef.current),[]);
  useEffect(()=>{ref.current?.contentWindow?.postMessage({type:'sterling.tv.activate',active},'*');},[active]);
  const stateCallback = useRef(onState); stateCallback.current = onState;
  const playerCallback = useRef(onPlayerState); playerCallback.current = onPlayerState;
  const readyRef = useRef(false);
  const paintedRef = useRef(false);
  const pendingCommands=useRef(new Map<string,Record<string,unknown>>());
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const failedRef=useRef(failed);failedRef.current=failed;
  const [reloadKey, setReloadKey] = useState(0);

  const appearance = useTheme();
  const lightPlayerShell = appearance === 'light';
  const appearanceRef = useRef(appearance); appearanceRef.current=appearance;
  useEffect(()=>{ window.dispatchEvent(new CustomEvent('sterling-tv-command',{detail:{action:'appearance',value:readMediaEdition().edition==='studio'?readMediaEdition().tone:appearance}})); },[appearance]);
  const documentAccess = useProtectedMediaDocument('tv', reloadKey);

  // The authenticated host is interactive while this optional media iframe loads.
  // A slow/broken player must never re-lock all SterlingHQ touch controls.
  useStartupPending(false);

  const onLoad = useCallback(() => {
    // Mobile WebKit can finish frame navigation before its one-shot "ready"
    // message reaches React's effect listener. The child repeats "ready"
    // until hydration; this extra onLoad nudge covers that race too.
    const frame = ref.current;
    if (frame?.contentWindow) frame.contentWindow.postMessage({
      type: MESSAGE_HYDRATE, values: readTvPreferences(), hostHeader:true,studio:readMediaEdition(),...(!activeRef.current?{active:false}:{}),appearance:readMediaEdition().edition==='studio'?readMediaEdition().tone:appearanceRef.current,icons8:useIcons8Experience.getState().options,
    }, '*');
  }, []);

  useEffect(() => {
    const onIcons8 = (event: Event) => {
      const options = (event as CustomEvent).detail;
      ref.current?.contentWindow?.postMessage({type:'sterling.tv.command',action:'icons8',options},'*');
    };
    window.addEventListener('sterling-icons8-updated', onIcons8);
    return () => window.removeEventListener('sterling-icons8-updated', onIcons8);
  }, []);

  useEffect(() => {
    const onMessage = (event: MessageEvent) => {
      const frame = ref.current;
      if (!frame || event.source !== frame.contentWindow || event.origin !== 'null') return;
      if(handleMediaHealth('tv',event.data,frame.contentWindow!)||handleMediaActivity('tv',event.data))return;
      const data = event.data;
      if (!data || typeof data !== 'object' || typeof data.type !== 'string') return;
      if (data.type === MESSAGE_READY) {
        readyRef.current = true;
        frame.contentWindow?.postMessage({
          type: MESSAGE_HYDRATE,
          values: readTvPreferences(), hostHeader:true,studio:readMediaEdition(),...(!activeRef.current?{active:false}:{}),appearance:readMediaEdition().edition==='studio'?readMediaEdition().tone:appearanceRef.current,icons8:useIcons8Experience.getState().options,
        }, '*'); // opaque-origin sandbox requires "*" for targetOrigin
        for(const command of pendingCommands.current.values())frame.contentWindow?.postMessage(command,'*');
        pendingCommands.current.clear();
      } else if(data.type === 'sterling.tv.painted') {
        paintedRef.current=true;setLoaded(true);setFailed(false);
      } else if(data.type === 'sterling.tv.focus-search') {
        window.dispatchEvent(new Event('sterling-tv-focus-search'));
      } else if(data.type === 'sterling.tv.suggestions') {
        const response=readMediaSuggestionResponse(data);
        if(response)window.dispatchEvent(new CustomEvent('sterling-tv-suggestions',{detail:response}));
      } else if(data.type === 'sterling.tv.state') {
        const theme=normalizeMediaTheme(data.theme);
        if(theme && typeof data.query==='string' && data.query.length<=200)stateCallback.current?.({theme,query:data.query});
      } else if(data.type === 'sterling.tv.nav') {
        // How many in-app steps Back can undo (media/nav-stack.js); the page owns the steps.
        if(Number.isInteger(data.depth)&&data.depth>=0&&data.depth<=50)window.dispatchEvent(new CustomEvent('sterling-tv-nav',{detail:data.depth}));
      } else if(data.type === 'sterling.tv.player-state') {
        if(typeof data.expanded==='boolean')playerCallback.current?.(data.expanded);
      } else if (data.type === MESSAGE_SAVE) {
        // Startup playback emits play-history writes before hydration. Never
        // overwrite persisted preferences with temporary boot defaults.
        if (!readyRef.current) return;
        if (!ALLOWED_KEYS.has(data.key) ||
            typeof data.value !== 'string' ||
            data.value.length > MAX_VALUE_LENGTH || new Blob([data.value]).size > MAX_VALUE_LENGTH) return;
        try { window.localStorage.setItem(STORAGE_PREFIX + data.key, data.value); }
        catch { /* browsing remains functional even with disabled storage */ }
      }
    };
    // A loaded iframe is not proof its scripts started. Make a blocked CDN
    // or mobile WebKit failure visible, with a TV-only retry path.

    window.addEventListener('message', onMessage);
    // Same-owner preference reconciliation must not interrupt an active stream.
    const refreshPreferences=(event:Event)=>{
      const ownerChanged=(event as CustomEvent<{ownerChanged?:boolean}>).detail?.ownerChanged===true;
      if(!ownerChanged&&!failedRef.current)return;
      readyRef.current=false;paintedRef.current=false;setLoaded(false);setFailed(false);setReloadKey(n=>n+1);
    };
    window.addEventListener('sterling-preferences-hydrated',refreshPreferences);
    const command=(event:Event)=>{
      const data=readMediaCommand('tv',(event as CustomEvent).detail);
      if(!data)return;
      const payload={type:'sterling.tv.command',...data};
      if(!readyRef.current){pendingCommands.current.set(data.action,payload);return;}
      ref.current?.contentWindow?.postMessage(payload,'*');
    };
    window.addEventListener('sterling-tv-command',command);



  return () => { window.removeEventListener('message',onMessage);window.removeEventListener('sterling-preferences-hydrated',refreshPreferences);window.removeEventListener('sterling-tv-command',command); };
  }, [reloadKey]);



  useEffect(()=>{if(!active||paintedRef.current)return;const timer=window.setTimeout(()=>{if(!paintedRef.current)setFailed(true);},15000);return()=>window.clearTimeout(timer);},[active,reloadKey]);

  return (
    <section
      aria-label="SterlingHQ TV workspace"
      data-testid="sterling-tv-workspace" aria-busy={!loaded&&!failed&&!documentAccess.error}
      style={{ position: 'relative', flex: 1, minWidth: 0, minHeight: 0,
        display: 'flex', overflow: 'hidden', background: lightPlayerShell ? '#f7f9fc' : '#0f0f0f' }}
    >
    {active&&!loaded&&!failed&&!documentAccess.error&&hasStartupCompleted()&&<div role="status" aria-label="Opening player" style={{position:'absolute',inset:0,zIndex:2,pointerEvents:'none',display:'grid',placeItems:'center',background:lightPlayerShell?'#f7f9fc':'#101923'}}><Icons8Loader workspace="tv" random={true} size="medium" text="Tuning television broadcast feed…" /></div>}
      {(failed || documentAccess.error) && (
        <div role="alert" style={{ position: 'absolute', inset: 0, zIndex: 3, display: 'grid',
          placeItems: 'center', color: lightPlayerShell ? '#151b26' : '#ededed', fontSize: 13 }}>
          <div style={{ textAlign: 'center', padding: 16 }}>
            <p>{documentAccess.error || 'TV did not initialize. Check the network or retry this player.'}</p>
            <button type="button" onClick={() => {
              readyRef.current = false;
              paintedRef.current=false;setLoaded(false);
              setFailed(false);
              setReloadKey(n => n + 1);
            }} style={{ cursor: 'pointer', marginTop: 12, padding: '8px 16px',
              border: '1px solid #888', color: lightPlayerShell ? '#151b26' : '#fff', background: lightPlayerShell ? '#fff' : '#222',
              borderRadius: 6 }}>Retry TV</button>
          </div>
        </div>
      )}
      {documentAccess.url && <iframe
        key={reloadKey}
        ref={ref}
        title="SterlingHQ TV player"
        data-testid="sterling-tv-frame"
        src={documentAccess.url}
        loading="eager"
        allow="autoplay; fullscreen; picture-in-picture; encrypted-media"
        allowFullScreen
        sandbox="allow-scripts allow-forms allow-downloads allow-presentation"
        referrerPolicy="no-referrer"
        onLoad={onLoad}
        onError={() => setFailed(true)}
        style={{ display: 'block', border: 0, width: '100%', height: '100%',
          flex: 1, minWidth: 0, minHeight: 0, background: lightPlayerShell ? '#f7f9fc' : '#0f0f0f' }}
      />}
    </section>
  );
}
