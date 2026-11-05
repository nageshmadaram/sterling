/**
 * One KITE appearance selector with Light, Dark, Europe, Magic and Stellar
 * choices. Selected state is explicitly marked in the same popover for all of
 * them, without a redundant standalone control or a second theme menu.
 * The icon stays compact to preserve the existing terminal header layout.
 */
import React from 'react';
import { useTheme, useSetTheme } from '../../store/useStore';
import {createPortal} from 'react-dom';
import {useAppearance} from '../../appearance/store';
import {THEME_PRESETS} from '../../appearance/catalog';
import {HallmarkThemeMenu} from '../HallmarkThemeMenu';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import {toLayoutPx} from '../../styles/applyViewportScale';

function SunIcon() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
      <circle cx="12" cy="12" r="4.2" />
      <path d="M12 2.4v2.4M12 19.2v2.4M4.2 4.2l1.7 1.7M18.1 18.1l1.7 1.7M2.4 12h2.4M19.2 12h2.4M4.2 19.8l1.7-1.7M18.1 5.9l1.7-1.7" />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d="M20.5 14.6A8.6 8.6 0 0 1 9.4 3.5a8.6 8.6 0 1 0 11.1 11.1Z" />
    </svg>
  );
}

export function ThemeToggle({ size = 32 }: { size?: number }) {
  const theme = useTheme();
  const {settings,update} = useAppearance();
  const setTheme = useSetTheme();
  const [open,setOpen]=React.useState(false);
  const anchor=React.useRef<HTMLButtonElement>(null);
  const panel=React.useRef<HTMLDivElement>(null);
  const [position,setPosition]=React.useState({top:52,right:12});
  useMobileBackLayer(open,()=>setOpen(false),'theme-menu');
  React.useEffect(()=>{
    if(!open)return;
    const close=(e:MouseEvent)=>{if(!anchor.current?.contains(e.target as Node)&&!panel.current?.contains(e.target as Node))setOpen(false);};
    const options=()=>Array.from(panel.current?.querySelectorAll<HTMLElement>('[role="menuitemradio"], summary')??[]).filter(el=>{
      for(let parent=el.parentElement; parent&&parent!==panel.current;parent=parent.parentElement){
        if(parent instanceof HTMLDetailsElement&&!parent.open&&!(el.tagName==='SUMMARY'&&el.parentElement===parent))return false;
      }
      return true;
    });
    options().find(el=>el.getAttribute('aria-checked')==='true')?.focus();
    const key=(e:KeyboardEvent)=>{
      if(e.key==='Escape'){setOpen(false);anchor.current?.focus();}
      if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){
        e.preventDefault();const items=options(),index=items.indexOf(document.activeElement as HTMLElement);
        const next=e.key==='Home'?0:e.key==='End'?items.length-1:(index+(e.key==='ArrowDown'?1:-1)+items.length)%items.length;
        items[next]?.focus();
      }
    };
    document.addEventListener('mousedown',close);document.addEventListener('keydown',key);
    return()=>{document.removeEventListener('mousedown',close);document.removeEventListener('keydown',key);};
  },[open]);
  const choose=(preset:string,base:'light'|'dark')=>{update({preset,base,accent:''});setTheme(base);setOpen(false);anchor.current?.focus();};
  return <><button ref={anchor} type="button" aria-label="Choose theme" title="Choose theme" aria-haspopup="menu" aria-expanded={open} className="sk-theme-toggle"
    onClick={()=>{const rect=anchor.current!.getBoundingClientRect();setPosition({top:toLayoutPx(rect.bottom+6),right:toLayoutPx(window.innerWidth-rect.right)});setOpen(!open);}}
    style={{width:size,height:size,border:0,background:'none',color:'var(--k-text)',display:'inline-flex',alignItems:'center',justifyContent:'center',cursor:'pointer'}}>
    {theme==='light'?<MoonIcon/>:<SunIcon/>}</button>
    {open&&createPortal(<div ref={panel} role="menu" aria-label="Themes" className="sterling-theme-menu" style={{position:'fixed',...position,zIndex:100120}}>
      <button type="button" role="menuitemradio" aria-checked={!settings.preset&&theme==='light'} onClick={()=>choose('','light')}>☀ Light <span className="sterling-theme-selected-mark" aria-hidden="true">{!settings.preset&&theme==='light'?'✓':''}</span></button>
      <button type="button" role="menuitemradio" aria-checked={!settings.preset&&theme==='dark'} onClick={()=>choose('','dark')}>☾ Dark <span className="sterling-theme-selected-mark" aria-hidden="true">{!settings.preset&&theme==='dark'?'✓':''}</span></button>
      <button type="button" role="menuitemradio" aria-checked={settings.preset==='europe'&&theme==='light'} onClick={()=>choose('europe','light')}>◈ Europe <span className="sterling-theme-selected-mark" aria-hidden="true">{settings.preset==='europe'&&theme==='light'?'✓':''}</span></button>
      <button type="button" role="menuitemradio" aria-checked={settings.preset==='magic'&&theme==='light'} onClick={()=>choose('magic','light')}><span className="sterling-magic-glyph" aria-hidden="true">✦</span> Magic <span className="sterling-theme-selected-mark" aria-hidden="true">{settings.preset==='magic'&&theme==='light'?'✓':''}</span></button>
      <button type="button" role="menuitemradio" aria-checked={settings.preset==='magic-dark'&&theme!=='light'} onClick={()=>choose('magic-dark','dark')}><span className="sterling-magic-glyph" aria-hidden="true">✦</span> Magic Dark <span className="sterling-theme-selected-mark" aria-hidden="true">{settings.preset==='magic-dark'&&theme!=='light'?'✓':''}</span></button>
      <button type="button" role="menuitemradio" aria-checked={settings.preset==='stellar'&&theme==='light'} onClick={()=>choose('stellar','light')}>◈ Stellar <span className="sterling-theme-selected-mark" aria-hidden="true">{settings.preset==='stellar'&&theme==='light'?'✓':''}</span></button>
      <button type="button" role="menuitemradio" aria-checked={settings.preset==='stellar-dark'&&theme!=='light'} onClick={()=>choose('stellar-dark','dark')}>◈ Stellar Dark <span className="sterling-theme-selected-mark" aria-hidden="true">{settings.preset==='stellar-dark'&&theme!=='light'?'✓':''}</span></button>
      <HallmarkThemeMenu selectedId={settings.preset} onChoose={p=>choose(p.id,p.dark?'dark':'light')} />
      <small>Favourites</small>
      {THEME_PRESETS.filter(p=>settings.favorites.includes(p.id)).map(p=><button key={p.id} role="menuitemradio" aria-checked={settings.preset===p.id} onClick={()=>choose(p.id,p.dark?'dark':'light')}><span style={{color:p.accent}}>●</span> {p.name}</button>)}
      {!settings.favorites.length&&<p>Save favourite themes in Config → Experience.</p>}
    </div>,document.body)}</>;
}
