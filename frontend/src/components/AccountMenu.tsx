import {InterfaceGuidelinesToggle} from './InterfaceGuidelinesToggle';
import { lazy, Suspense, useEffect, useRef, useState, type ReactNode } from 'react';
import { useSterlingProfile } from './kite/ProfileMenu';
import { useTheme, useSetTheme } from '../store/useStore';
import { useAppearance } from '../appearance/store';
import { HallmarkThemeMenu } from './HallmarkThemeMenu';
import { useIcons8Experience } from '../store/useIcons8Experience';
import {useAppInstall} from '../store/useAppInstall';
import {useDesktopDrawingsAvailability} from '../hooks/useDesktopDrawingsAvailability';
import { api } from '../utils/api';
import { clearAuthTokens } from '../utils/auth';
const DimensionalDrawingViewer=lazy(()=>import('./dimensional/DimensionalDrawingViewer'));

export function AccountMenu({children,mediaKind,showEurope=false}:{children?:ReactNode;mediaKind?:'tv'|'radio';showEurope?:boolean}) {
  const dialog=useRef<HTMLDialogElement>(null);
  const profile=useSterlingProfile();
  const theme=useTheme(),setTheme=useSetTheme(),appearance=useAppearance();
  const install=useAppInstall();
  const icons8=useIcons8Experience();
  const [installNote,setInstallNote]=useState('');
  const [drawingOpen,setDrawingOpen]=useState(false);
  const desktopDrawings=useDesktopDrawingsAvailability();
  useEffect(()=>{if(!desktopDrawings||mediaKind)setDrawingOpen(false);},[desktopDrawings,mediaKind]);
  const [error,setError]=useState(''),[busy,setBusy]=useState(false);
  // jsdom and older embedded browsers may not implement dialog.close().
  // A no-op is incorrect: clear the open state for that fallback as well.
  const close=()=>{
    const current=dialog.current;
    if(!current)return;
    if(typeof current.close==='function')current.close();
    else current.removeAttribute('open');
  };
  useEffect(()=>{const events=['sterling-home','sterling-close-account-menu'];events.forEach(name=>window.addEventListener(name,close));return()=>events.forEach(name=>window.removeEventListener(name,close));},[]);
  const action=(name:string)=>{close();requestAnimationFrame(()=>window.dispatchEvent(new Event(name)));};
  const openDrawings=()=>{if(!desktopDrawings||mediaKind)return;close();setDrawingOpen(true);};
  async function logout(){setBusy(true);try{await api.post('/api/v1/auth/logout',{});clearAuthTokens();window.location.reload();}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  const name=profile.data?.display_name||profile.data?.username||'Account';
  const initial=name.slice(0,1).toUpperCase();
  const isPreset=(id:string)=>appearance.settings.preset===id;
  const Row=({icon,label,onClick,danger,disabled,trailing}:{icon:string;label:string;onClick:()=>void;danger?:boolean;disabled?:boolean;trailing?:ReactNode})=>
    <button type="button" className={`am-row${danger?' am-row--danger':''}`} disabled={disabled} onClick={onClick}>
      <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round"><path d={icon}/></svg>
      <span>{label}</span>{trailing}
    </button>;
  return <><button className="account-menu-trigger" aria-label="Menu" aria-haspopup="dialog" onClick={()=>{
      const current=dialog.current;
      if(current && typeof current.showModal==='function')current.showModal();
      else current?.setAttribute('open','');
      if (mediaKind) window.dispatchEvent(new Event('sterling-media-menu-open'));
    }}>{profile.data?.photo?<img className="account-profile-photo" alt="" src={profile.data.photo}/>:<span aria-hidden="true">{initial}</span>}</button>
    <dialog ref={dialog} className="account-menu sdl-account" aria-label="Account and navigation" onClick={e=>{if(e.target===e.currentTarget)close();}}>
      <div className="account-menu-content">
        <span className="am-grab" aria-hidden="true" />
        <header className="am-head">
          <button type="button" className="account-identity am-identity" onClick={()=>action('sterling-open-profile')}>
            <span className="am-avatar" aria-hidden="true" style={profile.data?.photo?{backgroundImage:`url("${profile.data.photo}")`}:undefined}>{profile.data?.photo?'':initial}</span>
            <span className="am-identity__text"><strong>{name}</strong><small>View profile</small></span>
          </button>
          <button type="button" className="am-close" aria-label="Close menu" onClick={close}><svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round"><path d="M6 6l12 12M18 6L6 18"/></svg></button>
        </header>
        {mediaKind && <section className="account-media-settings am-section" aria-label={mediaKind==='tv'?'Space player settings':'Echo player settings'}
          onClick={event=>{if((event.target as HTMLElement).closest('button'))close();}}>
          <div id="sterling-media-account-settings" />
        </section>}
        <section className="am-section" aria-labelledby="am-appearance">
          <h3 id="am-appearance" className="am-label">Appearance</h3>
          <div className="account-theme am-themes" role="group" aria-label="Appearance">
            <div className="am-seg">
              {(['light','dark'] as const).map(value=><button key={value} type="button" aria-pressed={theme===value&&!appearance.settings.preset} onClick={()=>{appearance.update({preset:'',base:value,accent:''});setTheme(value);}}>
                {value==='light'?<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round"><path d="M12 3v2M12 19v2M5 5l1.4 1.4M17.6 17.6 19 19M3 12h2M19 12h2M5 19l1.4-1.4M17.6 6.4 19 5M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z"/></svg>:<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round"><path d="M20 14.5A8 8 0 0 1 9.5 4 7 7 0 1 0 20 14.5z"/></svg>}
                {value==='light'?'Light':'Dark'}</button>)}
            </div>
            <div className="am-chips">
              {/* These semantic themes apply in every workspace; Europe remains KITE-only. */}
              {([['magic','light','Magic'],['magic-dark','dark','Magic Dark'],['stellar','light','Stellar'],['stellar-dark','dark','Stellar Dark']] as const).map(([preset,base,label])=><button key={preset} type="button" className="am-chip" aria-pressed={(base==='light'?theme==='light':theme!=='light')&&isPreset(preset)} onClick={()=>{appearance.update({preset,base,accent:''});setTheme(base);close();}}>{label}</button>)}
              {showEurope && <button type="button" className="am-chip" aria-pressed={theme==='light'&&isPreset('europe')} onClick={()=>{appearance.update({preset:'europe',base:'light',accent:''});setTheme('light');close();}}>Europe</button>}
            </div>
          </div>
          <HallmarkThemeMenu selectedId={appearance.settings.preset} onChoose={p=>{
            const base = p.dark ? 'dark' : 'light';
            appearance.update({preset:p.id,base,accent:''});
            setTheme(base);
            close();
          }} />
          <InterfaceGuidelinesToggle/>
        </section>
        {children && <section className="am-section am-workspace" aria-label="Workspace" onClick={e=>{if((e.target as HTMLElement).closest('button'))close();}}>
          <h3 className="am-label">Workspace</h3>
          {children}
        </section>}
        <section className="am-section am-rows" aria-label="App">
          <Row icon="M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z" label="Switch workspace" onClick={()=>action('sterling-select-workspace')}/>
          <Row icon="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8z" label="Profile & security" onClick={()=>action('sterling-open-profile')}/>
          {!mediaKind&&desktopDrawings&&<Row icon="M3 3v18h18M7 15l4-4 3 3 5-6" label="Open dimensional drawings" onClick={openDrawings}/>}
          {!install.installed&&<Row icon="M12 3v12M7 10l5 5 5-5M5 21h14" label="Install app" onClick={()=>{if(install.prompt)void install.prompt.prompt();else setInstallNote(/iPhone|iPad/.test(navigator.userAgent)?'Safari → Share → Add to Home Screen':'Browser menu → Install app / Add to Home screen');}}/>}
          {installNote&&<p className="am-note" role="status">{installNote}</p>}
          <button type="button" className="am-row am-row--switch" role="switch" aria-checked={icons8.options.enabled} onClick={icons8.toggleMaster}>
            <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round"><path d="M12 3l2.2 6.8H21l-5.5 4 2.1 6.7L12 16.4 6.4 20.5l2.1-6.7L3 9.8h6.8z"/></svg>
            <span>Icons8 experience</span><span className="am-switch" aria-hidden="true" />
          </button>
          {/* Free Icons8 licence: a visible, linked credit wherever the app uses their art. */}
          <p className="am-credit">Icons and illustrations by <a href="https://icons8.com" target="_blank" rel="noopener noreferrer">Icons8</a></p>
        </section>
        <section className="am-section am-rows">
          <Row icon="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4M10 17l5-5-5-5M15 12H3" label="Sign out" danger disabled={busy} onClick={()=>void logout()}/>
          {error&&<p className="am-note am-note--error" role="alert">{error}</p>}
        </section>
      </div>
    </dialog>
    {!mediaKind&&desktopDrawings&&drawingOpen&&<Suspense fallback={<p role="status">Loading dimensional drawings…</p>}><DimensionalDrawingViewer onClose={()=>setDrawingOpen(false)}/></Suspense>}
  </>;
}
