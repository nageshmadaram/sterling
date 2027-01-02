import {WORKSPACE_NAMES} from '../workspaces/workspaceCatalog';
import {useEffect, useRef, useState, type ReactNode} from 'react';
import {DEFAULT_EXPERIENCE_OPTIONS, NAV_OPTIONS, orderedNavigation, useExperienceOptions} from '../../store/useExperienceOptions';
import {Glyph} from '../../art/glyphs/Glyph';
import {applicationSidebarAction} from '../../hooks/useApplicationSidebarHost';
import {NavigationIcon} from './NavigationIcon';
import {toggleKiteStatusCard} from '../../store/useKiteStatusCardStore';
import {useArchivedTools} from '../../hooks/useArchivedTools';
import type {NavItem} from './KiteLayout';

const GROUPS: {id: string; label: string; pages: readonly NavItem[]}[] = [
  {id: 'trading', label: 'Trading', pages: ['dashboard', 'positions', 'orders', 'holdings', 'more']},
  {id: 'research', label: 'Research', pages: ['pcr', 'backtest', 'data', 'astro']},
  {id: 'workspace', label: 'Workspace', pages: ['connect', 'help', 'changelog', 'todo', 'pr-report']},
];

function WorkflowGroup({label, active, current, initialOpen, children}: {
  label: string; active: boolean; current: NavItem; initialOpen: boolean; children: ReactNode;
}) {
  const [open, setOpen] = useState(initialOpen);
  const previousCurrent=useRef(current);
  // Default collapsed except the explicit Pinned group. Reveal an active
  // destination when the owner changes the page after this panel mounted.
  useEffect(() => {
    const changed=previousCurrent.current!==current;
    previousCurrent.current=current;
    if(changed&&active)setOpen(true);
  }, [active,current]);
  return <details className="stellar-workflow-group" data-active={active||undefined} open={open}
    onToggle={event => setOpen(event.currentTarget.open)}>
    <summary>{label}<span aria-hidden="true"><Glyph name="chevron-right" size={14}/></span></summary>
    <div className="stellar-workflow-items">{children}</div>
  </details>;
}

/** KITE owns these callbacks, including draft guards, panes and command dialogs. */
export function KiteSidebarNavigation({activeNav, onNavigate, onOpenSearch, onOpenLayout}: {
  activeNav: NavItem;
  onNavigate: (page: NavItem) => void;
  onOpenSearch: () => void;
  onOpenLayout: () => void;
}) {
  const options = useExperienceOptions(state => state.options);
  const {isToolVisible} = useArchivedTools();
  // A left navigation drawer is the recovery path for user-hidden shortcuts.
  // Do not reapply navHidden here; archived tool opt-in and the parent route owner still apply.
  const pages = orderedNavigation(NAV_OPTIONS.map(([id, label]) => ({id, label})), {...options, navHidden:[]})
    .filter(page => isToolVisible(page.id));
  // A saved custom order is explicit user intent, including across workflow groups.
  const pinned=options.pinnedNavigation
    .map(id=>pages.find(page=>page.id===id)).filter((page):page is (typeof pages)[number]=>page!==undefined);
  const customOrder = options.navOrder.length !== DEFAULT_EXPERIENCE_OPTIONS.navOrder.length
    || options.navOrder.some((id, index) => id !== DEFAULT_EXPERIENCE_OPTIONS.navOrder[index]);
  const groups = customOrder
    ? [{id: 'shortcuts', label: 'Your shortcuts', pages: pages.map(page => page.id)}] : GROUPS;
  return <>
    <div className="stellar-kite-heading"><span>{WORKSPACE_NAMES.kite}</span><small>Trading workspace</small></div>
    <nav className="stellar-kite-navigation" aria-label={`${WORKSPACE_NAMES.kite} tools`}>
      {pinned.length>0 && <WorkflowGroup label="Pinned" active={pinned.some(page=>page.id===activeNav)}
        current={activeNav} initialOpen>
        {pinned.map(page=><button key={page.id} type="button"
          aria-label={`Pinned ${page.label}`} aria-current={page.id===activeNav?'page':undefined}
          onClick={()=>{onNavigate(page.id);applicationSidebarAction();}}>
          <NavigationIcon id={page.id} size={18}/><span>{page.label}</span>
          {page.id===activeNav&&<i className="stellar-nav-current" aria-hidden="true"/>}
        </button>)}
      </WorkflowGroup>}
      {groups.map(group => {
        const items = pages.filter(page => group.pages.includes(page.id));
        if (!items.length) return null;
        return <WorkflowGroup key={group.id} label={group.label} current={activeNav}
          active={group.pages.includes(activeNav)} initialOpen={false}>
          {items.map(page => <button key={page.id} type="button"
            aria-current={page.id === activeNav ? 'page' : undefined}
            onClick={() => {onNavigate(page.id); applicationSidebarAction();}}>
            <NavigationIcon id={page.id} size={18}/>
            <span>{page.label}</span>
            {page.id === activeNav && <i className="stellar-nav-current" aria-hidden="true"/>}
          </button>)}
        </WorkflowGroup>;
      })}
    </nav>
    <div className="stellar-sidebar-actions" role="group" aria-label={`${WORKSPACE_NAMES.kite} workspace actions`}>
      <button type="button" onClick={() => applicationSidebarAction(onOpenSearch)} aria-label="Search and commands">
        <NavigationIcon id="command" size={18}/><span>Search</span><kbd>Ctrl K</kbd>
      </button>
      <div className="stellar-sidebar-utilities">
        <button type="button" onClick={() => applicationSidebarAction(onOpenLayout)} aria-label="Customize workspace">
          <NavigationIcon id="layout" size={17}/><span>Layout</span>
        </button>
        <button type="button" onClick={() => {toggleKiteStatusCard(); applicationSidebarAction();}} aria-label="Broker status">
          <NavigationIcon id="connect" size={17}/><span>Broker</span>
        </button>
      </div>
    </div>
  </>;
}
