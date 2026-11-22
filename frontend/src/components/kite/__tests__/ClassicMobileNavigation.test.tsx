// @vitest-environment jsdom
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {act,cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {ClassicMobileNavigation,measureClassicDrawerViewport} from '../ClassicMobileNavigation';
import {normalizeExperienceOptions,useExperienceOptions} from '../../../store/useExperienceOptions';

vi.mock('../../../hooks/useNavigationSwipe',()=>({useNavigationSwipe:()=>{}}));
vi.mock('../../../hooks/useMobileBackLayer',()=>({useMobileBackLayer:()=>{}}));
vi.mock('../../../hooks/useModalLayer',()=>({useModalLayer:()=>{}}));
const brokerState=vi.hoisted(()=>({connected:false,isSuccess:true,isFetching:false}));
vi.mock('../../../hooks/useKite',()=>({
  useKiteStatus:()=>({
    data:{connected:brokerState.connected},
    isSuccess:brokerState.isSuccess,
    isFetching:brokerState.isFetching,
  }),
}));

const ACCORDION_STORAGE_KEY='sterling:classic-mobile-drawer:expanded:v3';
beforeEach(()=>{
  brokerState.connected=false;
  brokerState.isSuccess=true;
  brokerState.isFetching=false;
  window.localStorage.removeItem(ACCORDION_STORAGE_KEY);
  useExperienceOptions.setState({options:normalizeExperienceOptions({})});
});
afterEach(()=>{
  cleanup();
  document.querySelectorAll('.mobile-pane-tabs[data-test-drawer-dock]').forEach(node=>node.remove());
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.localStorage.removeItem(ACCORDION_STORAGE_KEY);
});

const openDrawer=()=>{
  fireEvent.click(screen.getByRole('button',{name:'Open navigation'}));
  return screen.getByRole('dialog',{name:'Arc navigation'});
};
const openSearch=(drawer:HTMLElement)=>{
  expect(within(drawer).queryByRole('searchbox',{name:'Search navigation pages'})).toBeNull();
  fireEvent.click(within(drawer).getByRole('button',{name:'Search navigation'}));
  return within(drawer).getByRole('searchbox',{name:'Search navigation pages'});
};
const section=(drawer:HTMLElement,id:string)=>{
  const element=drawer.querySelector<HTMLElement>(`[data-group="${id}"]`);
  if(!element)throw Error(`Missing navigation section ${id}`);
  return element;
};

describe('Classic drawer viewport geometry',()=>{
  function dockAt(top:number,height=66){
    const dock=document.createElement('div');
    dock.className='mobile-pane-tabs';
    dock.dataset.testDrawerDock='true';
    document.body.appendChild(dock);
    const rect=()=>({
      x:0,y:top,left:0,top,right:360,bottom:top+height,
      width:360,height,toJSON:()=>({}),
    } as DOMRect);
    vi.spyOn(dock,'getBoundingClientRect').mockImplementation(rect);
    return dock;
  }
  function viewport(height:number,offsetTop=0){
    vi.stubGlobal('visualViewport',{
      height,offsetTop,addEventListener:vi.fn(),removeEventListener:vi.fn(),
    });
  }

  it('covers the entire KITE bottom navigation rather than ending above it',()=>{
    viewport(780);
    const dock=dockAt(696,64);
    expect(dock.getBoundingClientRect().top).toBe(696);
    expect(measureClassicDrawerViewport()).toEqual({top:0,height:780});
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    const dialog=openDrawer();
    const backdrop=dialog.closest<HTMLElement>('.sterling-classic-nav-backdrop');
    expect(backdrop).not.toBeNull();
    expect(backdrop).toHaveAttribute('data-covers-bottom-nav','true');
    expect(backdrop).toHaveStyle({top:'0px',height:'780px'});
    expect(dialog).toHaveAttribute('aria-modal','true');
    expect(dialog).toHaveAttribute('data-compact-height','false');
  });

  it('still fits the visual viewport above a visible software keyboard',()=>{
    viewport(450);
    dockAt(385,64);
    expect(measureClassicDrawerViewport()).toEqual({top:0,height:450});
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    const dialog=openDrawer();
    expect(dialog.closest('.sterling-classic-nav-backdrop')).toHaveStyle({height:'450px'});
    expect(dialog).toHaveAttribute('data-compact-height','true');
  });

  it('ignores bottom dock presence/visibility and follows translated viewport',()=>{
    viewport(600,25);
    const dock=dockAt(510,58);
    expect(measureClassicDrawerViewport()).toEqual({top:25,height:600});
    dock.style.display='none';
    expect(measureClassicDrawerViewport()).toEqual({top:25,height:600});
    dock.remove();
    expect(measureClassicDrawerViewport()).toEqual({top:25,height:600});
  });

  it('closes on the full-screen scrim without triggering underlying nav controls',()=>{
    viewport(780);
    const dock=dockAt(696,64);
    const bottomClick=vi.fn();
    dock.addEventListener('click',bottomClick);
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    const dialog=openDrawer();
    const backdrop=dialog.closest<HTMLElement>('.sterling-classic-nav-backdrop');
    expect(backdrop).not.toBeNull();
    fireEvent.click(backdrop!);
    expect(bottomClick).not.toHaveBeenCalled();
    expect(screen.getByRole('button',{name:'Open navigation'})).toHaveAttribute('aria-expanded','false');
  });
});

describe('Classic mobile navigation: GitHub-inspired grouping and shortcuts',()=>{
  it('shows Pinned first and expanded with all other sections collapsed by default',async()=>{
    const navigate=vi.fn();
    render(<ClassicMobileNavigation activeNav="pcr" onNavClick={navigate}/>);
    const trigger=screen.getByRole('button',{name:'Open navigation'});
    expect(trigger).toHaveAttribute('aria-expanded','false');
    const menuGlyph=trigger.querySelector('.sg-glyph--nav-breadcrumb');
    expect(menuGlyph).not.toBeNull();
    // Three filled horizontal bars plus one solid four-point sparkle.
    expect(menuGlyph?.querySelectorAll('path[fill="currentColor"]')).toHaveLength(4);
    const drawer=openDrawer();
    expect(trigger).toHaveAttribute('aria-expanded','true');
    expect(within(drawer).getByText('SterlingHQ')).toBeInTheDocument();
    expect(within(drawer).queryByText('YOUR WORKSPACE')).toBeNull();
    expect(within(drawer).queryByTitle('Browser network only; broker connection not verified')).toBeNull();
    const nav=within(drawer).getByRole('navigation',{name:'Arc destinations'});
    const groups=Array.from(nav.querySelectorAll('[data-group]')).map(node=>node.getAttribute('data-group'));
    expect(groups).toEqual(['pinned','trading','research','system']);
    expect(within(drawer).getByRole('button',{name:'Trading'})).toHaveAttribute('aria-expanded','false');
    expect(within(drawer).getByRole('button',{name:'Research'})).toHaveAttribute('aria-expanded','false');
    expect(within(drawer).getByRole('button',{name:'System'})).toHaveAttribute('aria-expanded','false');
    expect(within(drawer).getByRole('button',{name:'Pinned'})).toHaveAttribute('aria-expanded','true');
    expect(section(drawer,'pinned').querySelectorAll('.sterling-classic-nav-link')).toHaveLength(5);
    expect(within(drawer).getByRole('button',{name:'Settings'})).toBeInTheDocument();
    expect(within(drawer).queryByRole('button',{name:'Help'})).toBeNull();
    const actions=drawer.querySelector('.sterling-classic-nav-footer-icons');
    expect(actions).not.toBeNull();
    const buttons=within(actions as HTMLElement).getAllByRole('button');
    expect(buttons.map(button=>button.getAttribute('aria-label'))).toEqual([
      'Customize navigation & shortcuts','Settings','Broker connection status',
    ]);
    expect(buttons.every(button=>button.textContent?.trim()==='')).toBe(true);
    expect(buttons[0].querySelector('.sg-glyph--sliders')).not.toBeNull();
    expect(buttons[1].querySelector('.sg-glyph--settings')).not.toBeNull();
    expect(buttons[2].querySelector('.sg-glyph--shield')).not.toBeNull();
    expect(buttons[2].querySelector('.sterling-classic-nav-broker-success')).toBeNull();
    // The selected research route appears in Pinned while Research is collapsed.
    expect(within(section(drawer,'pinned')).getByRole('button',{name:'PCR'}))
      .toHaveAttribute('aria-current','page');
    expect(drawer.querySelectorAll('.sterling-classic-nav-item[data-current="true"]')).toHaveLength(1);
    fireEvent.click(within(drawer).getByRole('button',{name:'Trading'}));
    expect(within(drawer).getByRole('button',{name:'Trading'}))
      .toHaveAttribute('aria-expanded','true');
    fireEvent.click(within(section(drawer,'trading')).getByRole('button',{name:'Positions'}));
    expect(navigate).toHaveBeenCalledWith('positions');
    await waitFor(()=>expect(screen.queryByRole('dialog',{name:'Arc navigation'})).toBeNull());
  });

  it('places Edit before the pinned chevron and lets the chevron collapse and expand',()=>{
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    const drawer=openDrawer();
    const pinned=section(drawer,'pinned');
    const header=pinned.querySelector('.sterling-classic-nav-section-head');
    expect(header).not.toBeNull();
    const ordered=Array.from(header!.querySelectorAll('button')).map(button=>
      button.getAttribute('aria-label') || button.textContent?.trim());
    expect(ordered).toEqual(['Pinned','Edit pinned pages','Collapse Pinned']);
    const edit=within(pinned).getByRole('button',{name:'Edit pinned pages'});
    expect(edit.textContent?.trim()).toBe('');
    expect(edit.querySelector('.sg-glyph--pencil')).not.toBeNull();
    fireEvent.click(within(pinned).getByRole('button',{name:'Collapse Pinned'}));
    expect(within(pinned).getByRole('button',{name:'Pinned'})).toHaveAttribute('aria-expanded','false');
    expect(within(pinned).getByRole('button',{name:'Expand Pinned'})).toHaveAttribute('aria-expanded','false');
    fireEvent.click(within(pinned).getByRole('button',{name:'Expand Pinned'}));
    expect(within(pinned).getByRole('button',{name:'Pinned'})).toHaveAttribute('aria-expanded','true');
    expect(within(pinned).getByRole('button',{name:'Collapse Pinned'})).toHaveAttribute('aria-expanded','true');
  });

  it('does not dismiss the drawer when an unsaved trading draft rejects navigation',()=>{
    const navigate=vi.fn(()=>false);
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={navigate}/>);
    const drawer=openDrawer();
    fireEvent.click(within(drawer).getByRole('button',{name:'Trading'}));
    fireEvent.click(within(section(drawer,'trading')).getByRole('button',{name:'Orders'}));
    expect(navigate).toHaveBeenCalledWith('orders');
    expect(screen.getByRole('dialog',{name:'Arc navigation'})).toBeInTheDocument();
  });

  it('keeps only one active indicator when an expanded category also contains a pinned item',()=>{
    render(<ClassicMobileNavigation activeNav="pcr" onNavClick={vi.fn()}/>);
    const drawer=openDrawer();
    fireEvent.click(within(drawer).getByRole('button',{name:'Research'}));
    expect(within(section(drawer,'pinned')).getByRole('button',{name:'PCR'}))
      .toHaveAttribute('aria-current','page');
    expect(within(section(drawer,'research')).getByRole('button',{name:'PCR'}))
      .not.toHaveAttribute('aria-current');
    expect(drawer.querySelectorAll('.sterling-classic-nav-item[data-current="true"]')).toHaveLength(1);
    fireEvent.click(within(drawer).getByRole('button',{name:'Pinned'}));
    expect(within(section(drawer,'research')).getByRole('button',{name:'PCR'}))
      .toHaveAttribute('aria-current','page');
    expect(drawer.querySelectorAll('.sterling-classic-nav-item[data-current="true"]')).toHaveLength(1);
  });

  it('persists explicit accordion changes across drawer remount and reopen',()=>{
    const first=render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    const drawer=openDrawer();
    fireEvent.click(within(drawer).getByRole('button',{name:'Pinned'}));
    fireEvent.click(within(drawer).getByRole('button',{name:'Research'}));
    expect(JSON.parse(window.localStorage.getItem(ACCORDION_STORAGE_KEY)||'{}'))
      .toMatchObject({pinned:false,trading:false,research:true,system:false});
    first.unmount();
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    const reloaded=openDrawer();
    expect(within(reloaded).getByRole('button',{name:'Pinned'}))
      .toHaveAttribute('aria-expanded','false');
    expect(within(reloaded).getByRole('button',{name:'Trading'}))
      .toHaveAttribute('aria-expanded','false');
    expect(within(reloaded).getByRole('button',{name:'Research'}))
      .toHaveAttribute('aria-expanded','true');
    expect(within(reloaded).getByRole('button',{name:'System'}))
      .toHaveAttribute('aria-expanded','false');
  });

  it('does not auto-expand an unpinned current section or accept malformed saved preferences',()=>{
    window.localStorage.setItem(ACCORDION_STORAGE_KEY,
      JSON.stringify({pinned:'yes',trading:false,research:true,system:null}));
    useExperienceOptions.setState({options:normalizeExperienceOptions({pinnedNavigation:[]})});
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    const drawer=openDrawer();
    expect(within(drawer).getByRole('button',{name:'Pinned'})).toHaveAttribute('aria-expanded','true');
    expect(within(drawer).getByRole('button',{name:'Trading'})).toHaveAttribute('aria-expanded','false');
    expect(within(drawer).getByRole('button',{name:'Research'})).toHaveAttribute('aria-expanded','true');
    expect(within(drawer).getByRole('button',{name:'System'})).toHaveAttribute('aria-expanded','false');
  });

  it('opens search from the header icon, handles keyboard focus and dismisses with Escape',()=>{
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    const drawer=openDrawer();
    const search=openSearch(drawer);
    expect(within(drawer).getByRole('button',{name:'Close search'}))
      .toHaveAttribute('aria-expanded','true');
    fireEvent.focus(search);
    expect(drawer).toHaveAttribute('data-search-focused','true');
    fireEvent.blur(search);
    expect(drawer).toHaveAttribute('data-search-focused','false');
    fireEvent.keyDown(search,{key:'Escape'});
    expect(within(drawer).queryByRole('searchbox',{name:'Search navigation pages'})).toBeNull();
    expect(within(section(drawer,'pinned')).getByRole('button',{name:'PCR'})).toBeInTheDocument();
  });

  it('hides unchecked destinations from groups, saved pins, pin editor and search',()=>{
    useExperienceOptions.setState({options:normalizeExperienceOptions({
      navHidden:['astro','data','backtest','pcr'],
      extendedVersionEnabled:false,
      pinnedNavigation:['pcr','astro','dashboard'],
    })});
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    const drawer=openDrawer();
    for(const label of ['Astrology','Data','Backtest','PCR']){
      expect(within(drawer).queryByRole('button',{name:label})).toBeNull();
    }
    expect(drawer.querySelector('[data-group="research"]')).toBeNull();
    const search=openSearch(drawer);
    fireEvent.change(search,{target:{value:'astro'}});
    expect(within(drawer).getByText('No matching pages')).toBeInTheDocument();
    expect(within(drawer).queryByRole('button',{name:'Astrology'})).toBeNull();
    fireEvent.change(search,{target:{value:'Options Intelligence'}});
    expect(within(drawer).getByText('No matching pages')).toBeInTheDocument();
    fireEvent.click(within(drawer).getByRole('button',{name:'Close search'}));
    fireEvent.click(within(section(drawer,'pinned')).getByRole('button',{name:'Edit pinned pages'}));
    expect(within(drawer).queryByRole('button',{name:'Remove PCR from pinned'})).toBeNull();
    expect(within(drawer).queryByRole('button',{name:'Add Data to pinned'})).toBeNull();
    expect(useExperienceOptions.getState().options.pinnedNavigation).toContain('pcr');

    // Restoring visibility restores saved pin preferences, without making a
    // display checkbox an authorization grant or mutating desktop bookmarks.
    act(()=>useExperienceOptions.getState().update({navHidden:[]}));
    fireEvent.click(within(drawer).getByRole('button',{name:'Done editing pinned pages'}));
    expect(within(section(drawer,'pinned')).getByRole('button',{name:'PCR'})).toBeInTheDocument();
    expect(within(section(drawer,'pinned')).getByRole('button',{name:'Astrology'})).toBeInTheDocument();
    fireEvent.click(within(drawer).getByRole('button',{name:'Research'}));
    expect(within(section(drawer,'research')).getByRole('button',{name:'Data'})).toBeInTheDocument();
  });

  it('shows one active Settings route when searching footer destinations',()=>{
    render(<ClassicMobileNavigation activeNav="connect" onNavClick={vi.fn()}/>);
    const drawer=openDrawer();
    fireEvent.change(openSearch(drawer),
      {target:{value:'Settings'}});
    expect(within(drawer).getByRole('button',{name:'Settings',current:'page'})).toBeInTheDocument();
    const matches=drawer.querySelectorAll('[aria-current="page"]');
    expect(matches).toHaveLength(1);
  });

  it('pins and unpins without changing desktop bookmarks or mobile bottom navigation',()=>{
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    const drawer=openDrawer();
    const before=useExperienceOptions.getState().options;
    expect(within(drawer).queryByRole('button',{name:'Unpin PCR'})).toBeNull();
    expect(within(drawer).queryByRole('button',{name:'Pin PCR'})).toBeNull();
    fireEvent.click(within(section(drawer,'pinned')).getByRole('button',{name:'Edit pinned pages'}));
    fireEvent.click(within(drawer).getByRole('button',{name:'Remove PCR from pinned'}));
    let options=useExperienceOptions.getState().options;
    expect(options.pinnedNavigation).not.toContain('pcr');
    expect(options.desktopBookmarks).toEqual(before.desktopBookmarks);
    expect(options.mobileBarOrder).toEqual(before.mobileBarOrder);
    fireEvent.click(within(drawer).getByRole('button',{name:'Add PCR to pinned'}));
    options=useExperienceOptions.getState().options;
    expect(options.pinnedNavigation).toContain('pcr');
    expect(options.desktopBookmarks).toEqual(before.desktopBookmarks);
    fireEvent.click(within(drawer).getByRole('button',{name:'Done editing pinned pages'}));
    expect(within(section(drawer,'pinned')).getByRole('button',{name:'PCR'})).toBeInTheDocument();
    expect(within(drawer).queryByRole('button',{name:'Remove PCR from pinned'})).toBeNull();
  });

  it('provides an empty-pinned recovery action without changing user preferences',()=>{
    useExperienceOptions.setState({options:normalizeExperienceOptions({pinnedNavigation:[]})});
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    const drawer=openDrawer();
    const empty=within(section(drawer,'pinned')).getByRole('button',{name:'Choose pages to pin'});
    expect(useExperienceOptions.getState().options.pinnedNavigation).toHaveLength(0);
    fireEvent.click(empty);
    expect(within(drawer).getByText('Manage pinned')).toBeInTheDocument();
    fireEvent.click(within(drawer).getByRole('button',{name:'Add PCR to pinned'}));
    expect(useExperienceOptions.getState().options.pinnedNavigation).toContain('pcr');
    fireEvent.click(within(drawer).getByRole('button',{name:'Done editing pinned pages'}));
    expect(within(section(drawer,'pinned')).getByRole('button',{name:'PCR'})).toBeInTheDocument();
  });

  it('opens the existing navigation editor and preserves its event contract',async()=>{
    const handler=vi.fn();
    window.addEventListener('sterling-open-profile',handler);
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    const drawer=openDrawer();
    fireEvent.click(within(drawer).getByRole('button',{name:'Customize navigation & shortcuts'}));
    await waitFor(()=>expect(handler).toHaveBeenCalledOnce());
    expect((handler.mock.calls[0][0] as CustomEvent).detail).toEqual({section:'navigation'});
    await waitFor(()=>expect(screen.queryByRole('dialog',{name:'Arc navigation'})).toBeNull());
    window.removeEventListener('sterling-open-profile',handler);
  });

  it('only shows the broker success check after a verified connected status',()=>{
    const view=render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    const drawer=openDrawer();
    expect(within(drawer).getByRole('button',{name:'Broker connection status'}))
      .not.toContainElement(drawer.querySelector('.sterling-classic-nav-broker-success'));
    brokerState.connected=true;
    view.rerender(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    const connected=within(drawer).getByRole('button',{name:'Broker connection (connected)'});
    expect(connected.querySelector('.sterling-classic-nav-broker-success')).not.toBeNull();
    brokerState.isFetching=true;
    view.rerender(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    expect(within(drawer).getByRole('button',{name:'Broker connection status'})
      .querySelector('.sterling-classic-nav-broker-success')).toBeNull();
  });

  it('routes unknown page search to existing symbol lookup without claiming broker readiness',async()=>{
    const search=vi.fn();
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()} onSearch={search}/>);
    const drawer=openDrawer();
    fireEvent.change(openSearch(drawer),
      {target:{value:'NIFTY'}});
    fireEvent.click(within(drawer).getByRole('button',{name:'Search symbols in watchlist'}));
    await waitFor(()=>expect(search).toHaveBeenCalledOnce());
  });
});
