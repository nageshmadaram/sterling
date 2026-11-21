// @vitest-environment jsdom
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {ClassicMobileNavigation} from '../ClassicMobileNavigation';
import {normalizeExperienceOptions,useExperienceOptions} from '../../../store/useExperienceOptions';

vi.mock('../../../hooks/useNavigationSwipe',()=>({useNavigationSwipe:()=>{}}));
vi.mock('../../../hooks/useMobileBackLayer',()=>({useMobileBackLayer:()=>{}}));
vi.mock('../../../hooks/useModalLayer',()=>({useModalLayer:()=>{}}));

beforeEach(()=>{
  useExperienceOptions.setState({options:normalizeExperienceOptions({})});
});
afterEach(()=>cleanup());

describe('Classic mobile navigation: compact institutional drawer',()=>{
  it('keeps pinned expanded, category accordions collapsed and System utilities sticky',async()=>{
    const navigate=vi.fn();
    render(<ClassicMobileNavigation activeNav="pcr" onNavClick={navigate}/>);
    const trigger=screen.getByRole('button',{name:'Open navigation'});
    expect(trigger).toHaveAttribute('aria-expanded','false');
    expect(trigger.querySelector('.sg-glyph--nav-breadcrumb')).not.toBeNull();
    fireEvent.click(trigger);
    const drawer=screen.getByRole('dialog',{name:'Arc navigation'});
    expect(trigger).toHaveAttribute('aria-expanded','true');
    expect(within(drawer).getByText('SterlingHQ')).toBeInTheDocument();
    expect(within(drawer).getByRole('button',{name:'Pinned'})).toHaveAttribute('aria-expanded','true');
    expect(drawer.querySelectorAll('[data-group="pinned"] .sterling-classic-nav-link')).toHaveLength(5);
    expect(within(drawer).getByRole('button',{name:'Trading'})).toHaveAttribute('aria-expanded','false');
    expect(within(drawer).getByRole('button',{name:'Research'})).toHaveAttribute('aria-expanded','false');
    expect(within(drawer).getByRole('button',{name:'System'})).toHaveAttribute('aria-expanded','false');
    expect(within(drawer).getByRole('button',{name:'Settings'})).toBeInTheDocument();
    expect(within(drawer).getByRole('button',{name:'Help'})).toBeInTheDocument();
    expect(within(drawer).getByRole('button',{name:'PCR'})).toHaveAttribute('aria-current','page');
    expect(drawer.querySelector('.sterling-classic-nav-item[data-current="true"]')).toBeInTheDocument();
    fireEvent.click(within(drawer).getByRole('button',{name:'Positions'}));
    expect(navigate).toHaveBeenCalledWith('positions');
    await waitFor(()=>expect(screen.queryByRole('dialog',{name:'Arc navigation'})).toBeNull());
  });

  it('searches eligible routes instantly, without reviving extended-only destinations',()=>{
    useExperienceOptions.setState({options:normalizeExperienceOptions({
      navHidden:['pcr'],extendedVersionEnabled:false,pinnedNavigation:['pcr','options-intelligence'],
    })});
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    fireEvent.click(screen.getByRole('button',{name:'Open navigation'}));
    const drawer=screen.getByRole('dialog',{name:'Arc navigation'});
    expect(within(drawer).getByRole('button',{name:'PCR'})).toBeInTheDocument();
    const search=within(drawer).getByRole('searchbox',{name:'Search navigation pages'});
    fireEvent.change(search,{target:{value:'Options Intelligence'}});
    expect(within(drawer).getByText('No matching pages')).toBeInTheDocument();
    expect(within(drawer).queryByRole('button',{name:'Options Intelligence'})).toBeNull();
    fireEvent.change(search,{target:{value:'pcr'}});
    expect(within(drawer).getByText('1 matching page')).toBeInTheDocument();
    expect(within(drawer).getByRole('button',{name:'PCR'})).toBeInTheDocument();
    expect(within(drawer).queryAllByRole('button',{name:'PCR'})).toHaveLength(1);
  });

  it('supports pin and unpin without modifying desktop bookmarks or mobile dock',()=>{
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    fireEvent.click(screen.getByRole('button',{name:'Open navigation'}));
    const drawer=screen.getByRole('dialog',{name:'Arc navigation'});
    const before=useExperienceOptions.getState().options;
    fireEvent.click(within(drawer).getByRole('button',{name:'Unpin PCR'}));
    let options=useExperienceOptions.getState().options;
    expect(options.pinnedNavigation).not.toContain('pcr');
    expect(options.desktopBookmarks).toEqual(before.desktopBookmarks);
    expect(options.mobileBarOrder).toEqual(before.mobileBarOrder);
    fireEvent.change(within(drawer).getByRole('searchbox',{name:'Search navigation pages'}),
      {target:{value:'pcr'}});
    fireEvent.click(within(drawer).getByRole('button',{name:'Pin PCR'}));
    options=useExperienceOptions.getState().options;
    expect(options.pinnedNavigation).toContain('pcr');
    expect(options.desktopBookmarks).toEqual(before.desktopBookmarks);
  });

  it('preserves the navigation editor and its account event contract',async()=>{
    const handler=vi.fn();
    window.addEventListener('sterling-open-profile',handler);
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    fireEvent.click(screen.getByRole('button',{name:'Open navigation'}));
    const drawer=screen.getByRole('dialog',{name:'Arc navigation'});
    fireEvent.click(within(drawer).getByRole('button',{name:'Customize navigation & shortcuts'}));
    await waitFor(()=>expect(handler).toHaveBeenCalledOnce());
    expect((handler.mock.calls[0][0] as CustomEvent).detail).toEqual({section:'navigation'});
    await waitFor(()=>expect(screen.queryByRole('dialog',{name:'Arc navigation'})).toBeNull());
    window.removeEventListener('sterling-open-profile',handler);
  });

  it('keeps symbol lookup explicit instead of claiming broker connectivity',async()=>{
    const search=vi.fn();
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()} onSearch={search}/>);
    fireEvent.click(screen.getByRole('button',{name:'Open navigation'}));
    const drawer=screen.getByRole('dialog',{name:'Arc navigation'});
    expect(within(drawer).getByTitle('Browser network only; broker connection not verified')).toBeInTheDocument();
    fireEvent.change(within(drawer).getByRole('searchbox',{name:'Search navigation pages'}),
      {target:{value:'NIFTY'}});
    fireEvent.click(within(drawer).getByRole('button',{name:'Search symbols in watchlist'}));
    await waitFor(()=>expect(search).toHaveBeenCalledOnce());
  });
});
