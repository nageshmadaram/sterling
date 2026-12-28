/**
 * One KITE appearance selector with Light, Dark, Europe, Magic, Stellar and Meridian
 * choices. Selected state is explicitly marked in the same popover for all of
 * them, without a redundant standalone control or a second theme menu.
 * The icon stays compact to preserve the existing terminal header layout.
 */
import React from 'react';
import { useTheme, useSetTheme } from '../../store/useStore';
import {createStudioPortal as createPortal} from '../../studio/StudioPortal';
import {useAppearance} from '../../appearance/store';
import {THEME_PRESETS} from '../../appearance/catalog';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
import {toLayoutPx} from '../../styles/applyViewportScale';
import { Glyph } from '../../art/glyphs/Glyph';

function SunIcon() {
  return (
    <Glyph name="sun" size={15} weight={2} />
  );
}

function MoonIcon() {
  return (
    <Glyph name="moon" size={15} weight={2} />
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
      {([['sterling-control','light','Sterling Control'],['sterling-control-dark','dark','Sterling Control Dark']] as const).map(([preset,base,label])=><button key={preset} type="button" role="menuitemradio" aria-checked={settings.preset===preset&&(base==='light'?theme==='light':theme!=='light')} onClick={()=>choose(preset,base)}>{label}<span className="sterling-theme-selected-mark" aria-hidden="true">{settings.preset===preset?'✓':''}</span></button>)}
      <button type="button" role="menuitemradio" aria-checked={settings.preset==='lightv2'&&theme==='light'} onClick={()=>choose('lightv2','light')}>LightV2 <span className="sterling-theme-selected-mark" aria-hidden="true">{settings.preset==='lightv2'&&theme==='light'?'✓':''}</span></button>
      <button type="button" role="menuitemradio" aria-checked={!settings.preset&&theme==='light'} onClick={()=>choose('','light')}>☀ Light <span className="sterling-theme-selected-mark" aria-hidden="true">{!settings.preset&&theme==='light'?'✓':''}</span></button>
      <button type="button" role="menuitemradio" aria-checked={!settings.preset&&theme==='dark'} onClick={()=>choose('','dark')}>☾ Dark <span className="sterling-theme-selected-mark" aria-hidden="true">{!settings.preset&&theme==='dark'?'✓':''}</span></button>
      <button type="button" role="menuitemradio" aria-checked={settings.preset==='europe'&&theme==='light'} onClick={()=>choose('europe','light')}>◈ Europe <span className="sterling-theme-selected-mark" aria-hidden="true">{settings.preset==='europe'&&theme==='light'?'✓':''}</span></button>
      <button type="button" role="menuitemradio" aria-checked={settings.preset==='magic'&&theme==='light'} onClick={()=>choose('magic','light')}><span className="sterling-magic-glyph" aria-hidden="true">✦</span> Magic <span className="sterling-theme-selected-mark" aria-hidden="true">{settings.preset==='magic'&&theme==='light'?'✓':''}</span></button>
      <button type="button" role="menuitemradio" aria-checked={settings.preset==='magic-dark'&&theme!=='light'} onClick={()=>choose('magic-dark','dark')}><span className="sterling-magic-glyph" aria-hidden="true">✦</span> Magic Dark <span className="sterling-theme-selected-mark" aria-hidden="true">{settings.preset==='magic-dark'&&theme!=='light'?'✓':''}</span></button>
      <button type="button" role="menuitemradio" aria-checked={settings.preset==='stellar'&&theme==='light'} onClick={()=>choose('stellar','light')}>◈ Stellar <span className="sterling-theme-selected-mark" aria-hidden="true">{settings.preset==='stellar'&&theme==='light'?'✓':''}</span></button>
      <button type="button" role="menuitemradio" aria-checked={settings.preset==='stellar-dark'&&theme!=='light'} onClick={()=>choose('stellar-dark','dark')}>◈ Stellar Dark <span className="sterling-theme-selected-mark" aria-hidden="true">{settings.preset==='stellar-dark'&&theme!=='light'?'✓':''}</span></button>
      <button type="button" role="menuitemradio" aria-checked={settings.preset==='meridian'&&theme==='light'} onClick={()=>choose('meridian','light')}><span className="sterling-meridian-glyph" aria-hidden="true">◐</span> Meridian <span className="sterling-theme-selected-mark" aria-hidden="true">{settings.preset==='meridian'&&theme==='light'?'✓':''}</span></button>
      <button type="button" role="menuitemradio" aria-checked={settings.preset==='meridian-dark'&&theme!=='light'} onClick={()=>choose('meridian-dark','dark')}><span className="sterling-meridian-glyph" aria-hidden="true">◐</span> Meridian Dark <span className="sterling-theme-selected-mark" aria-hidden="true">{settings.preset==='meridian-dark'&&theme!=='light'?'✓':''}</span></button>
    </div>,document.body)}</>;
}
