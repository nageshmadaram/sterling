import {InterfaceGuidelinesToggle} from './InterfaceGuidelinesToggle';
import { lazy, Suspense, useEffect, useRef, useState, type ReactNode } from 'react';
import { useSterlingProfile } from './kite/ProfileMenu';
import { useTheme, useSetTheme } from '../store/useStore';
import { useAppearance } from '../appearance/store';
import { HallmarkThemeMenu } from './HallmarkThemeMenu';
import { useIcons8Experience } from '../store/useIcons8Experience';
import { Icons8Icon } from './icons8/Icons8Icon';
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
  return <><button className="account-menu-trigger" aria-label="Menu" aria-haspopup="dialog" onClick={()=>{
      const current=dialog.current;
      if(current && typeof current.showModal==='function')current.showModal();
      else current?.setAttribute('open','');
      if (mediaKind) window.dispatchEvent(new Event('sterling-media-menu-open'));
    }}>{profile.data?.photo?<img className="account-profile-photo" alt="" src={profile.data.photo}/>:<span aria-hidden="true">{(profile.data?.display_name||profile.data?.username||'S').slice(0,1).toUpperCase()}</span>}</button>
    <dialog ref={dialog} className="account-menu" aria-label="Account and navigation" onClick={e=>{if(e.target===e.currentTarget)close();}}>
      <div className="account-menu-content"><header><button className="account-identity" onClick={()=>action('sterling-open-profile')}>
        <strong>{profile.data?.display_name||profile.data?.username||'Account'}</strong></button><button aria-label="Close menu" onClick={close}>{icons8.options.enabled && icons8.options.icons ? <Icons8Icon name="close" size={14} /> : '×'}</button></header>
      {mediaKind && <section className="account-media-settings" aria-label={mediaKind==='tv'?'Space player settings':'Echo player settings'}
        onClick={event=>{if((event.target as HTMLElement).closest('button'))close();}}>
        <div id="sterling-media-account-settings" />
      </section>}
      <button onClick={()=>action('sterling-open-profile')}>{icons8.options.enabled&&icons8.options.icons&&<Icons8Icon name="user" size={14}/>}{' '}Profile &amp; security</button>
      {!mediaKind&&desktopDrawings&&<button type="button" onClick={openDrawings}>{icons8.options.enabled&&icons8.options.icons&&<Icons8Icon name="chart" size={14}/>}{' '}Open dimensional drawings</button>}
      <button onClick={()=>action('sterling-select-workspace')}>{icons8.options.enabled&&icons8.options.icons&&<Icons8Icon name="grid" size={14}/>}{' '}Switch workspace</button>
      <div className="account-theme" role="group" aria-label="Appearance">
        {(['light','dark'] as const).map(value=><button key={value} aria-pressed={theme===value&&!appearance.settings.preset} onClick={()=>{appearance.update({preset:'',base:value,accent:''});setTheme(value);}}>{value==='light'?'☀ Light':'☾ Dark'}</button>)}
        {/* Magic is app-wide, so it is offered in every workspace's menu. */}
        {([['magic','light','Magic'],['magic-dark','dark','Magic Dark']] as const).map(([preset,base,label])=><button key={preset} type="button" aria-pressed={(base==='light'?theme==='light':theme!=='light')&&appearance.settings.preset===preset} onClick={()=>{appearance.update({preset,base,accent:''});setTheme(base);close();}}><span className="sterling-magic-glyph" aria-hidden="true">{icons8.options.enabled && icons8.options.icons ? <Icons8Icon name="sparkles" size={14} /> : '✦'}</span> {label}</button>)}
        {showEurope && <button type="button" aria-pressed={theme==='light'&&appearance.settings.preset==='europe'} onClick={()=>{appearance.update({preset:'europe',base:'light',accent:''});setTheme('light');close();}}>◈ Europe</button>}
      </div>
    <InterfaceGuidelinesToggle/>
      <HallmarkThemeMenu selectedId={appearance.settings.preset} onChoose={p=>{
        const base = p.dark ? 'dark' : 'light';
        appearance.update({preset:p.id,base,accent:''});
        setTheme(base);
        close();
      }} />
      {children && <div onClick={e=>{if((e.target as HTMLElement).closest('button'))close();}}>{children}</div>}
      {!install.installed&&<button type="button" onClick={()=>{if(install.prompt)void install.prompt.prompt();else setInstallNote(/iPhone|iPad/.test(navigator.userAgent)?'Safari → Share → Add to Home Screen':'Browser menu → Install app / Add to Home screen');}}>Install app</button>}
      {installNote&&<p role="status">{installNote}</p>}
      <button type="button" aria-pressed={icons8.options.enabled} onClick={icons8.toggleMaster}><span aria-hidden="true">{icons8.options.enabled && icons8.options.icons ? <Icons8Icon name="spark" size={14} /> : '✦'}</span> Icons8 Experience: {icons8.options.enabled ? 'On' : 'Off'}</button>
      <button disabled={busy} onClick={()=>void logout()}>{icons8.options.enabled&&icons8.options.icons&&<Icons8Icon name="lock" size={14}/>}{' '}Sign out</button>{error&&<p role="alert">{error}</p>}
      </div>
    </dialog>
    {!mediaKind&&desktopDrawings&&drawingOpen&&<Suspense fallback={<p role="status">Loading dimensional drawings…</p>}><DimensionalDrawingViewer onClose={()=>setDrawingOpen(false)}/></Suspense>}
  </>;
}
