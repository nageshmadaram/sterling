import {useEffect,useState} from 'react';
import {createPortal} from 'react-dom';
import {useExperienceOptions} from '../../store/useExperienceOptions';
import {NAV_OPTIONS,orderedNavigation} from '../../store/useExperienceOptions';
import {AccountMenu} from '../AccountMenu';
import {useAppearance} from '../../appearance/store';
import {useTheme} from '../../store/useStore';
import {isActiveWorkbenchAppearance} from '../../styles/workbenchTheme';
import {ClassicMobileNavigation} from './ClassicMobileNavigation';
import type {NavItem} from './KiteLayout';

const pages=NAV_OPTIONS.map(([id,label])=>({id,label}));

/** The classic mobile header has one account owner and an independent left
 * navigation drawer. This avoids passing pages as AccountMenu children, which
 * previously disabled its unified mobile account overview. */
export function MobileExperienceMenu({activeNav,onNavClick,onSearch,navigationInHeader=false}:{
  activeNav:NavItem;
  onNavClick:(nav:NavItem)=>boolean|void;
  userName?:string;tools?:Array<{id:NavItem;label:string}>;
  onSearch?:()=>void;
  navigationInHeader?:boolean;
}){
  const options=useExperienceOptions(s=>s.options);
  const preset=useAppearance(s=>s.settings.preset);
  const theme=useTheme();
  const hasShellDrawer=isActiveWorkbenchAppearance(preset,theme)||
    (preset==='lightv2'&&theme==='light');
  const [host,setHost]=useState<HTMLElement|null>(null);
  useEffect(()=>setHost(document.getElementById('sterling-mobile-header-actions')),[]);
  // Preserve the route owner's eligibility gates and don't accidentally
  // offer a route from an unregistered or extended-only page.
  const pagesEligible=orderedNavigation(pages,options);
  const active=pagesEligible.some(item=>item.id===activeNav);
  return host?createPortal(
    <div className="sterling-mobile-controls">
      {!hasShellDrawer&&!navigationInHeader&&<ClassicMobileNavigation activeNav={activeNav} onNavClick={onNavClick} onSearch={onSearch}/>}
      <button type="button" className="sterling-mobile-search" aria-label="Search watchlist"
        onClick={onSearch||(()=>window.dispatchEvent(new Event('kite-open-watchlist-search')))}>⌕</button>
      <AccountMenu showEurope/>
      {!active&&<span className="st-sr-only">Current page is available in navigation</span>}
    </div>,host):null;
}
