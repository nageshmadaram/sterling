import {InterfaceGuidelinesToggle} from './InterfaceGuidelinesToggle';
import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { useSterlingProfile } from './kite/ProfileMenu';
import { useTheme, useSetTheme } from '../store/useStore';
import { useAppearance } from '../appearance/store';
import { useIcons8Experience } from '../store/useIcons8Experience';
import { Glyph } from '../art/glyphs/Glyph';
import {useAppInstall} from '../store/useAppInstall';
import {signOutThisBrowser} from '../utils/signOut';
import {disconnectPushDevice} from './kite/PushSettings';
import type {AccountSection} from './stellar/StellarAccountHeading';
import {MobileSheetPanel} from './navigation/MobileSheetPanel';
import {useStudioSurface} from '../studio/useStudioSurface';

const AccountMenuRow=({icon,label,onClick,danger,disabled,trailing}:{icon:string;label:string;onClick:()=>void;danger?:boolean;disabled?:boolean;trailing?:ReactNode})=>
    <button type="button" className={`am-row${danger?' am-row--danger':''}`} disabled={disabled} onClick={onClick}>
      <Glyph name={icon} size={18}/>
      <span>{label}</span>{trailing}
    </button>;


export function AccountMenu({children,mediaKind,showEurope=false}:{children?:ReactNode;mediaKind?:'tv'|'radio';showEurope?:boolean}) {
  const surface=useStudioSurface();
  const dialog=useRef<HTMLDialogElement>(null);
  const sheetPanelRef=useRef<HTMLDivElement>(null);
  const returnFromProfile=useRef(false);
  const [mobileSheet,setMobileSheet]=useState(()=>window.matchMedia?.('(max-width:900px)').matches ?? false);
  const menuId=useId();
  const [menuOpen,setMenuOpen]=useState(false);
  const [delegatedOpen,setDelegatedOpen]=useState(false);
  const profile=useSterlingProfile();
  const theme=useTheme(),setTheme=useSetTheme(),appearance=useAppearance();
  const lightV2=appearance.settings.preset==='lightv2' && theme==='light';
  const stellar=surface['data-edition']==='studio'||appearance.settings.interfaceMode==='new';
  const install=useAppInstall();
  const icons8=useIcons8Experience();
  const [installNote,setInstallNote]=useState('');
  const [error,setError]=useState(''),[busy,setBusy]=useState(false);
  useEffect(()=>{
    const media=window.matchMedia?.('(max-width:900px)');
    const sync=()=>setMobileSheet(media?.matches??false);
    media?.addEventListener?.('change',sync);
    return()=>media?.removeEventListener?.('change',sync);
  },[]);
  // jsdom and older embedded browsers may not implement dialog.close().
  // A no-op is incorrect: clear the open state for that fallback as well.
  const close=()=>{
    const current=dialog.current;
    if(!current)return;
    if(typeof current.close==='function')current.close();
    else current.removeAttribute('open');
    setMenuOpen(false);
  };
  useEffect(()=>{
    const dismiss=()=>{returnFromProfile.current=false;setDelegatedOpen(false);close();};
    const events=['sterling-home','sterling-close-account-menu'];
    events.forEach(name=>window.addEventListener(name,dismiss));
    const profileClosed=()=>{
      setDelegatedOpen(false);
      // Return to account overview only when this menu launched the detail
      // sheet. Defer until the previous modal has released focus and inert.
      requestAnimationFrame(()=>{
        if(!returnFromProfile.current)return;
        returnFromProfile.current=false;
        const current=dialog.current;
        if(!current||current.open||!(window.matchMedia?.('(max-width:900px)').matches??false))return;
        if(typeof current.showModal==='function')current.showModal();
        else current.setAttribute('open','');
        setMenuOpen(true);
      });
    };
    window.addEventListener('sterling-profile-closed',profileClosed);
    return()=>{
      events.forEach(name=>window.removeEventListener(name,dismiss));
      window.removeEventListener('sterling-profile-closed',profileClosed);
    };
  },[]);
  // Native showModal owns focus; this only prevents mobile document drift when
  // Safari would otherwise scroll the page behind an open account sheet.
  useEffect(()=>{
    if(!menuOpen)return;
    const prior=document.body.style.overflow;
    document.body.style.overflow='hidden';
    return()=>{document.body.style.overflow=prior;};
  },[menuOpen]);
  const action=(name:string)=>{close();requestAnimationFrame(()=>window.dispatchEvent(new Event(name)));};
  const information=(page:'about'|'help')=>{close();requestAnimationFrame(()=>window.dispatchEvent(new CustomEvent('sterling-open-information',{detail:page})));};
  const account=(section:AccountSection)=>{
    returnFromProfile.current=mobileSheet;
    close();
    requestAnimationFrame(()=>window.dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section}})));
  };
  async function logout(){setBusy(true);try{await signOutThisBrowser(disconnectPushDevice);window.location.reload();}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  const name=profile.data?.display_name||profile.data?.username||'Account';
  const initial=name.slice(0,1).toUpperCase();
  const identity=<><span className="am-avatar" aria-hidden="true" style={profile.data?.photo?{backgroundImage:`url("${profile.data.photo}")`}:undefined}>{profile.data?.photo?'':initial}</span><span className="am-identity__text"><strong>{name}</strong><small>{stellar?'SterlingHQ account':'View profile'}</small></span></>;
  const isPreset=(id:string)=>appearance.settings.preset===id;
  return <><button {...surface} className="account-menu-trigger" aria-label="Menu" aria-haspopup="dialog" aria-expanded={menuOpen||delegatedOpen} aria-controls={mobileSheet&&!mediaKind&&!children?'sterling-profile-dialog':menuId} onClick={()=>{
      // A single mobile ProfileMenu portal owns Account -> Profile -> Security
      // and browser Back. Do not mount a second native dialog over it.
      // Media retains its legacy menu until its player-specific actions have
      // been migrated to the shared overlay.
      if(mobileSheet&&!mediaKind&&!children){
        setDelegatedOpen(true);
        window.dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:'overview'}}));
        return;
      }
      const current=dialog.current;
      if(current?.open)return;
      if(current && typeof current.showModal==='function')current.showModal();
      else current?.setAttribute('open','');
      setMenuOpen(true);
      if (mediaKind) window.dispatchEvent(new Event('sterling-media-menu-open'));
    }}>{profile.data?.photo?<img className="account-profile-photo" alt="" src={profile.data.photo}/>:<span aria-hidden="true">{initial}</span>}</button>
    <dialog {...surface} id={menuId} ref={dialog} className={`account-menu sdl-account${mobileSheet?' sterling-account-sheet-modal':''}`} aria-label="Account and navigation" onClose={()=>setMenuOpen(false)} onClick={e=>{if(e.target===e.currentTarget)close();}}>
      <MobileSheetPanel panelRef={sheetPanelRef} mobile={mobileSheet} initialSnap="expanded"
        className="account-menu-content" label="account menu" onDismiss={close}>
        {!mobileSheet&&<span className="am-grab" aria-hidden="true" />}
        <header className="am-head">
          {stellar?<div className="account-identity am-identity">{identity}</div>:<button type="button" className="account-identity am-identity" onClick={()=>action('sterling-open-profile')}>{identity}</button>}
          <button type="button" className="am-close" aria-label="Close menu" onClick={close}><Glyph name="close" size={18}/></button>
        </header>
        {mediaKind && <section className="account-media-settings am-section" aria-label={mediaKind==='tv'?'Space player settings':'Echo player settings'}
          onClick={event=>{if((event.target as HTMLElement).closest('button'))close();}}>
          <div id="sterling-media-account-settings" />
        </section>}
        {!stellar && !mobileSheet && <section className="am-section" aria-labelledby="am-appearance">
          <h3 id="am-appearance" className="am-label">Appearance</h3>
          <div className="account-theme am-themes" role="group" aria-label="Appearance">
            <div className="am-seg">
              {(['light','dark'] as const).map(value=><button key={value} type="button" aria-pressed={theme===value&&!appearance.settings.preset} onClick={()=>{appearance.update({preset:'',base:value,accent:''});setTheme(value);}}>
                {value==='light'?<Glyph name="sun" size={18}/>:<Glyph name="moon" size={18}/>}
                {value==='light'?'Light':'Dark'}</button>)}
            </div>
            <details className="sx-theme-list"><summary>More themes <Glyph name="chevron-down" size={15}/></summary>
            <div className="am-chips">
              {/* These semantic themes apply in every workspace; Europe remains KITE-only. */}
              {([['sterling-control','light','SterlingHQ Control'],['sterling-control-dark','dark','SterlingHQ Control Dark'],['magic','light','Magic'],['magic-dark','dark','Magic Dark'],['stellar','light','Stellar'],['stellar-dark','dark','Stellar Dark'],['meridian','light','Meridian'],['meridian-dark','dark','Meridian Dark']] as const).map(([preset,base,label])=><button key={preset} type="button" className="am-chip" aria-pressed={(base==='light'?theme==='light':theme!=='light')&&isPreset(preset)} onClick={()=>{appearance.update({preset,base,accent:''});setTheme(base);close();}}>{label}</button>)}
              {showEurope && <button type="button" className="am-chip" aria-pressed={theme==='light'&&isPreset('europe')} onClick={()=>{appearance.update({preset:'europe',base:'light',accent:''});setTheme('light');close();}}>Europe</button>}
            </div>
            </details>
          </div>
          <InterfaceGuidelinesToggle/>
        </section>}
        {stellar && <section className="am-section am-rows" aria-label="Account settings">
          <h3 className="am-label">Account settings</h3>
          <AccountMenuRow icon="user" label="Profile" onClick={()=>account('profile')}/>
          <AccountMenuRow icon="shield" label="Security & sessions" onClick={()=>account('security')}/>
          <AccountMenuRow icon="settings" label="Navigation & shortcuts" onClick={()=>account('navigation')}/>
          <AccountMenuRow icon="sparkles" label={mobileSheet?"Appearance Studio":"Appearance"} onClick={()=>account('appearance')} trailing={<small>{lightV2?'LightV2':appearance.settings.preset.startsWith('sterling-control')?(theme==='light'?'Control Light':'Control Dark'):appearance.settings.preset==='stellar-dark'?'Stellar Dark':'Stellar'}</small>}/>
        </section>}
        {children && <section className="am-section am-workspace" aria-label="Workspace" onClick={e=>{if((e.target as HTMLElement).closest('button'))close();}}>
          <h3 className="am-label">Workspace</h3>
          {children}
        </section>}
        <section className="am-section am-rows" aria-label="App">
          <AccountMenuRow icon="workspace-switch" label="Switch workspace" onClick={()=>action('sterling-select-workspace')}/>
          {!stellar && <AccountMenuRow icon="user" label="Profile & security" onClick={()=>action('sterling-open-profile')}/>}
          {!stellar && <AccountMenuRow icon="sparkles" label={mobileSheet?"Appearance Studio":"Appearance"} onClick={()=>account('appearance')}/>}
          {!stellar && <AccountMenuRow icon="settings" label="Navigation & shortcuts" onClick={()=>account('navigation')}/>}
          {!install.installed&&<AccountMenuRow icon="download" label="Install app" onClick={()=>{if(install.prompt)void install.prompt.prompt();else setInstallNote(/iPhone|iPad/.test(navigator.userAgent)?'Safari → Share → Add to Home Screen':'Browser menu → Install app / Add to Home screen');}}/>}
          {installNote&&<p className="am-note" role="status">{installNote}</p>}
          {!stellar && !mobileSheet && <button type="button" className="am-row am-row--switch" role="switch" aria-checked={icons8.options.enabled} onClick={icons8.toggleMaster}>
            <Glyph name="sparkles" size={18}/>
            <span>Icons &amp; presentation</span><span className="am-switch" aria-hidden="true" />
          </button>}
          {/* Every icon, illustration and loader is original SterlingHQ art: nothing to credit. */}
        </section>
        <section className="am-section am-rows">
          <AccountMenuRow icon="logout" label="Sign out" danger disabled={busy} onClick={()=>void logout()}/>
          {stellar && <p className="am-note">This browser only. Manage all devices in account settings.</p>}
          {error&&<p className="am-note am-note--error" role="alert">{error}</p>}
        </section>
        <nav className="sx-account-info" aria-label="Information">
          <button type="button" onClick={()=>information('about')}>About SterlingHQ</button>
          <button type="button" onClick={()=>information('help')}>Help &amp; access</button>
        </nav>
      </MobileSheetPanel>
    </dialog>
  </>;
}
