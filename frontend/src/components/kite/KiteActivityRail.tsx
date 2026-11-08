import {NavigationIcon} from './NavigationIcon';
import { useExperienceOptions, orderedNavigation, NAV_OPTIONS } from '../../store/useExperienceOptions';
import React, {useState} from 'react';
import { k } from '../../styles/kiteUI';
import { NavItem } from './KiteLayout';
import { toggleKiteStatusCard } from '../../store/useKiteStatusCardStore';

interface KiteActivityRailProps {
  activeNav: NavItem;
  onNavClick: (nav: NavItem) => void;
  onOpenCommandPalette: () => void;
  onOpenCustomizeLayout: () => void;
}

const CLASSIC_RAIL_ITEMS: Array<{ id: NavItem; label: string; icon: string }> = [
  { id: 'dashboard', label: 'Main Dashboard', icon: '📊' },
  { id: 'positions', label: 'Positions', icon: '💼' },
  { id: 'orders', label: 'Orders', icon: '📝' },
  { id: 'holdings', label: 'Holdings', icon: '🏛' },
  { id: 'astro', label: 'Astrology', icon: '🔮' },
  { id: 'pcr', label: 'PCR Analytics', icon: '📈' },
  { id: 'backtest', label: 'Backtest', icon: '🔬' },
  { id: 'data', label: 'Data Lake', icon: '💾' },
  // Without this entry MorePane — Operations, Bids, Funds, Mutual Funds, Alerts — is
  // reachable only by changing the default section in settings or by dispatching
  // a kite-nav-click event. There is no way to click to it.
  { id: 'more', label: 'More', icon: '⋯' },
];

const EXTENDED_RAIL_ITEMS: Array<{id:NavItem;label:string}> = NAV_OPTIONS.map(([id,label])=>({id,label}));

export function KiteActivityRail({
  activeNav,
  onNavClick,
  onOpenCommandPalette,
  onOpenCustomizeLayout,
}: KiteActivityRailProps) {
  const navOptions=useExperienceOptions(s=>s.options);
  const [expanded,setExpanded]=useState(()=>{try{return localStorage.getItem('sterling:kite:rail-expanded')==='true';}catch{return false;}});
  // The new wide rail is an Extended Version feature. Classic is always 48px.
  const railExpanded=navOptions.extendedVersionEnabled && expanded;
  const toggle=()=>setExpanded(previous=>{const next=!previous;try{localStorage.setItem('sterling:kite:rail-expanded',String(next));}catch{}return next;});
  return (
    <aside
      aria-label="Kite navigation"
      style={{
        width: railExpanded ? 230 : 48,
        flexShrink: 0,
        height: '100%',
        background: 'var(--k-surface-3, #181b20)',
        borderRight: '1px solid var(--k-border-strong-4, #272c34)',
        display: 'flex',
        flexDirection: 'column',
        alignItems: railExpanded ? 'stretch' : 'center',
        padding: '8px 0',
        zIndex: 140,
        userSelect: 'none',
      }}
    >
      <div style={{display:'flex',flexDirection:railExpanded ?'row':'column',justifyContent:railExpanded ?'space-between':'center',alignItems:'center',padding:'0 7px',gap:5}}>
      {/* Top Logo / Brand Icon */}
      <button
        type="button"
        onClick={onOpenCommandPalette}
        title="Search & Command Palette (Ctrl+K)"
        style={{
          width: 34,
          height: 34,
          borderRadius: 'var(--sdl-radius-md, 8px)',
          border: '1px solid var(--k-border)',
          background: 'var(--k-surface-2)',
          color: 'var(--k-brand)',
          fontSize: 16,
          fontWeight: 800,
          cursor: 'pointer',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          marginBottom: 12,
          boxShadow: 'none',
        }}
      >
        <NavigationIcon id="command" size={18} />
      </button>

      {navOptions.extendedVersionEnabled&&<button type="button" onClick={toggle} aria-expanded={railExpanded} aria-label={railExpanded ?'Collapse Kite navigation':'Expand Kite navigation'} title={railExpanded ?'Collapse navigation':'Expand navigation'} style={{width:railExpanded ?34:28,height:34,marginBottom:12,border:0,background:'transparent',color:'var(--k-dim)',cursor:'pointer',display:'grid',placeItems:'center',borderRadius: 'var(--sdl-radius-md, 8px)'}}><NavigationIcon id={railExpanded ?'minimize':'maximize'} size={16}/></button>}
      </div>
      {/* Main Activity Rail Navigation Items */}
      <div style={{ flex: 1, minHeight:0, overflowY:'auto', overscrollBehavior:'contain', display: 'flex', flexDirection: 'column', gap: 4, width: '100%', alignItems:railExpanded ?'stretch':'center', padding:railExpanded ?'0 8px':0 }}>
        {orderedNavigation(navOptions.extendedVersionEnabled ? EXTENDED_RAIL_ITEMS : CLASSIC_RAIL_ITEMS,navOptions).map((item) => {
          const active = activeNav === item.id;
          return (
            <button
              key={item.id}
              type="button"
              data-testid={`rail-${item.id}`}
              aria-current={active ? 'page' : undefined}
              onClick={() => onNavClick(item.id)}
              title={item.label}
              aria-label={item.label}
              style={{
                width: railExpanded ? '100%' : 38,
                flexShrink:0,
                minHeight: 38,
                borderRadius: 'var(--sdl-radius-md, 8px)',
                border: 0,
                background: active ? 'var(--k-surface-2)' : 'transparent',
                color: active ? 'var(--k-brand)' : 'var(--k-ink-5, #94a3b8)',
                fontSize: 16,
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: railExpanded ? 'flex-start' : 'center',
                gap:10,
                padding: railExpanded ? '0 10px' : 0,
                textAlign:'left',
                position: 'relative',
                transition: 'color .15s ease, background-color .15s ease',
              }}
            >
              {active && (
                <span
                  style={{
                    position: 'absolute',
                    left: 0,
                    top: 8,
                    bottom: 8,
                    width: 3,
                    borderRadius: '0 3px 3px 0',
                    background: 'var(--k-brand)',
                  }}
                />
              )}
              <NavigationIcon id={item.id}/>
              {railExpanded&&<span style={{fontSize:12,fontWeight:active?700:500,overflow:'hidden',textOverflow:'ellipsis',whiteSpace:'nowrap'}}>{item.label}</span>}
            </button>
          );
        })}
      </div>

      {/* Bottom Actions: Customize Layout & Kite Account */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6, alignItems: railExpanded ?'stretch':'center', width: '100%', padding: railExpanded ?'8px 8px 0':'8px 0 0', borderTop: '1px solid var(--k-border-2)' }}>
        <button
          type="button"
          onClick={onOpenCustomizeLayout}
          title="Customize Workspace Layout"
          aria-label="Customize Layout"
          style={{
            width: railExpanded ?'100%':36,
            height: 36,
            borderRadius: 7,
            border: 0,
            background: 'transparent',
            color: 'var(--k-dim)',
            fontSize: 15,
            cursor: 'pointer',
            display: 'flex',
            alignItems: 'center',
            justifyContent:railExpanded ?'flex-start':'center',
            gap:10,
            paddingLeft:railExpanded ?10:0,
          }}
        >
          <NavigationIcon id="settings" size={18} />{railExpanded&&<span style={{fontSize:12}}>Customize layout</span>}
        </button>

        <button
          type="button"
          onClick={() => toggleKiteStatusCard()}
          title="Zerodha Kite Account & Session"
          aria-label="Kite Account Status"
          style={{
            width: railExpanded ?'100%':36,
            height: 36,
            borderRadius: 7,
            border: 0,
            background: 'transparent',
            color: 'var(--k-dim)',
            fontSize: 15,
            cursor: 'pointer',
            display: 'flex',
            alignItems: 'center',
            justifyContent:railExpanded ?'flex-start':'center',
            gap:10,
            paddingLeft:railExpanded ?10:0,
          }}
        >
          <NavigationIcon id="account" size={18} />{railExpanded&&<span style={{fontSize:12}}>Broker status</span>}
        </button>
      </div>
    </aside>
  );
}
