import { createPortal } from 'react-dom';
import { useCallback, useState, useLayoutEffect, useEffect } from 'react';
import { TvWorkspace } from '../components/tv/TvWorkspace';
import { RadioWorkspace } from '../components/radio/RadioWorkspace';
import { MediaHeaderControls } from '../components/media/MediaHeaderControls';
import { MediaAccountSettings } from '../components/media/MediaAccountSettings';
import {useAppearance} from '../appearance/store';
import {isStellarPreset} from '../styles/stellarTheme';
import {useTheme} from '../store/useStore';
export default function MediaWorkspace({ feature, active = true }: { feature: 'tv' | 'radio'; active?: boolean }) {
  const stellarPreset = useAppearance(s => s.settings.preset);
  const selectedTheme = useTheme();
  const stellarLayout = isStellarPreset(stellarPreset) &&
    (stellarPreset==='stellar' ? selectedTheme==='light' : selectedTheme!=='light');
  const [state, setState] = useState<{ query: string }>({ query: '' });
  const onState = useCallback((value: { query: string }) => setState({ query: value.query }), []);
  const [toolbar,setToolbar]=useState<HTMLElement|null>(null);
  const [menuHost,setMenuHost]=useState<HTMLElement|null>(null);
  useLayoutEffect(() => {
    // AccountMenu lives in the outer router and may commit after this
    // suspended media workspace. Re-resolve its portal host when the menu
    // opens rather than permanently falling back to the header's sun button.
    const resolveHosts = () => {
      const nextToolbar = document.getElementById('workspace-toolbar');
      const nextMenu = document.getElementById('sterling-media-account-settings');
      setToolbar(previous => previous === nextToolbar ? previous : nextToolbar);
      setMenuHost(previous => previous === nextMenu ? previous : nextMenu);
    };
    resolveHosts();
    const onMenuOpen = () => resolveHosts();
    window.addEventListener('sterling-media-menu-open', onMenuOpen);
    const observer = new MutationObserver(() => {
      resolveHosts();
      if (document.getElementById('workspace-toolbar') &&
          document.getElementById('sterling-media-account-settings')) observer.disconnect();
    });
    if (!document.getElementById('workspace-toolbar') ||
        !document.getElementById('sterling-media-account-settings')) {
      observer.observe(document.body, { childList: true, subtree: true });
    }
    return () => {
      observer.disconnect();
      window.removeEventListener('sterling-media-menu-open', onMenuOpen);
    };
  }, [feature,active]);
  const command = (action: string, value?: string) => window.dispatchEvent(new CustomEvent(`sterling-${feature}-command`, { detail: { action, value } }));
  useEffect(()=>{if(!active)return;const onKey=(event:KeyboardEvent)=>{
    const target=event.target as Element;if(event.defaultPrevented||event.ctrlKey||event.metaKey||event.altKey||target.closest?.('input,textarea,select,[contenteditable=true],dialog[open],[role=dialog]'))return;
    const key=event.key.toLowerCase();if(key===' '&&target.closest?.('button,a,[role=button]'))return;
    if(!['k',' ','f','m','j','l','arrowleft','arrowright','arrowup','arrowdown','home','end','<','>',',','.','c','t','i','/','0','1','2','3','4','5','6','7','8','9'].includes(key)&&!(['n','p'].includes(key)&&event.shiftKey))return;
    event.preventDefault();if(key==='f'){const frame=document.querySelector<HTMLIFrameElement>(`[data-testid=sterling-${feature}-frame]`);if(document.fullscreenElement)void document.exitFullscreen();else void frame?.requestFullscreen?.();return;}
    window.dispatchEvent(new CustomEvent(`sterling-${feature}-command`,{detail:{action:'shortcut',value:(event.shiftKey&&['n','p'].includes(key)?'shift+':'')+key}}));
  };document.addEventListener('keydown',onKey);return()=>document.removeEventListener('keydown',onKey);},[feature,active]);
  return <main className={`workspace-media${stellarLayout?' stellar-media-workspace':''}`} aria-label={feature === 'tv' ? 'Space workspace' : 'Echo workspace'}>
    {stellarLayout && <header className="stellar-media-studio">
      <div><p className="st-eyebrow">{feature === 'tv' ? 'SPACE / TELEVISION' : 'ECHO / RADIO'}</p><h1>{feature === 'tv' ? 'Your watch studio' : 'Your listening room'}</h1></div>
      <p>{feature === 'tv' ? 'Discover channels, manage your queue and watch live.' : 'Discover stations, build your queue and keep listening.'}</p>
    </header>}
    {active && toolbar && createPortal(
      <MediaHeaderControls kind={feature} query={state.query} onQuery={value => command('search', value)} onFeatures={() => command('more')} settingsInAccountMenu={!!menuHost} />,
      toolbar)}
    {active && menuHost && createPortal(<MediaAccountSettings kind={feature}
      onFeatures={() => command('more')} />, menuHost)}
    {feature === 'tv' ? <TvWorkspace active={active} onState={onState} /> : <RadioWorkspace active={active} onState={onState} />}
  </main>;
}
