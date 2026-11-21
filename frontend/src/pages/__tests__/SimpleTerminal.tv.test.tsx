import {useAppearance,DEFAULT_APPEARANCE} from '../../appearance/store';
import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';

vi.mock('../../components/kite/board/KiteSessionBar', () => ({ KiteSessionBar: () => <div data-testid="global-kite-session">Session status</div> }));

const mobileTitleFixture = vi.hoisted(() => ({ initial: '' }));
vi.mock('../../components/kite/KiteTab', () => ({
  KiteTab: () => {
    React.useEffect(() => {
      if (mobileTitleFixture.initial) window.dispatchEvent(new CustomEvent('kite-mobile-pane-title', {detail:mobileTitleFixture.initial}));
    }, []);
    return <div data-testid="kite-trading-docks">Trading docks</div>;
  },
}));
vi.mock('../../components/radio/RadioWorkspace', () => ({
  RadioWorkspace: () => <div data-testid="fake-radio-content">Radio content</div>,
}));
vi.mock('../../components/tv/TvWorkspace', () => ({
  TvWorkspace: () => <div data-testid="fake-tv-content">TV content</div>,
}));
vi.mock('../../components/kite/ProfileMenu', () => ({
  ProfileMenu: () => <div data-testid="fake-profile">Profile</div>,
  useSterlingProfile: () => ({ data: { username: 'operator' } }),
}));
vi.mock('../../components/SterlingLogo', () => ({
  SterlingLogo: () => <span>Logo</span>,
}));
vi.mock('../../components/kite/ThemeToggle', () => ({
  ThemeToggle: () => <button className="sk-theme-toggle" type="button" aria-label="Choose theme">KITE appearance</button>,
}));
vi.mock('../../components/sim/SimBanner', () => ({
  SimBanner: () => <span>Simulation banner</span>,
}));
vi.mock('../../components/kite/MobileExperienceMenu', () => ({
  MobileExperienceMenu: () => <div>Trading mobile navigation</div>,
}));
vi.mock('../../hooks/useSim', () => ({
  useSimStatus: () => ({ isSuccess: true, isError: false }),
  isOwnerDenied: () => false,
}));
vi.mock('../../components/kite/navigationDensity', () => ({
  groupPrimaryNavigation: (items: unknown[]) => ({ primary: items, overflow: [] }),
}));
vi.mock('../../store/useKiteSettings', () => {
  const settings = { defaultSection: 'pcr' };
  const hook = Object.assign(
    (selector: (s: typeof settings) => unknown) => selector(settings),
    { getState: () => settings },
  );
  return { useKiteSettings: hook };
});

import { useExperienceOptions, readExperienceOptions } from '../../store/useExperienceOptions';
import { useViewStore } from '../../store/useViewStore';
import { SimpleTerminal } from '../SimpleTerminal';
// The wordmark typography lives in workspace.css (shared by Kite, Echo and Space), not inline styles.
import workspaceCss from '../../styles/workspace.css?raw';
import { resetDraftGuard, setDraftDirty } from '../../components/kite/config/unsavedDraftGuard';

beforeEach(() => {
  mobileTitleFixture.initial = '';
  localStorage.clear();
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:''});
  sessionStorage.clear();
  resetDraftGuard();
  useViewStore.setState({ view: 'live' });
  useExperienceOptions.setState({ options: readExperienceOptions() });
});
afterEach(() => {
  cleanup(); resetDraftGuard(); vi.restoreAllMocks(); window.history.replaceState({}, '', '/');
});

describe('Sterling Spectrum navigation and Home', () => {
  it('matches the shared 56px Echo and Space header scale and brand typography',()=>{
    render(<SimpleTerminal/>);
    const row=document.querySelector<HTMLElement>('.sterling-header-row');
    expect(row).not.toBeNull();
    expect(row).toHaveStyle({height:'56px',minHeight:'56px',padding:'0px 16px'});
    const style=document.createElement('style');style.textContent=workspaceCss;document.head.appendChild(style);
    try {
      const home=screen.getByRole('button',{name:'SterlingHQ Home'});
      expect(home).toHaveClass('sterling-home-button','workspace-wordmark');
      const title=Array.from(home.querySelectorAll('span'))
        .find(node=>node.textContent?.trim()==='SterlingHQ');
      expect(title).toHaveClass('sterling-brand-text');
      // jsdom keeps the stylesheet's '.12em' spelling, so compare the numeric value.
      const computed=getComputedStyle(title!);
      expect(computed.fontSize).toBe('14px');
      expect(computed.letterSpacing).toMatch(/em$/);
      expect(parseFloat(computed.letterSpacing)).toBe(0.12);
    } finally { style.remove(); }
  });

  it('starts with one KITE toggle and a clickable SterlingHQ Home', () => {
    render(<SimpleTerminal />);
    expect(screen.getByRole('button',{name:'SterlingHQ Home'})).toBeInTheDocument();
    expect(screen.getByTestId('spectrum-active-label')).toHaveTextContent('Arc');
    expect(screen.getByTestId('spectrum-active-label').tagName).toBe('SPAN');
    expect(screen.getByRole('button',{name:'Switch workspace from Arc'})).toBeInTheDocument();
    expect(screen.queryByTestId('spectrum-tv-tab')).toBeNull();
    expect(screen.getByRole('button',{name:'Choose theme'})).toBeInTheDocument();
    expect(document.querySelector('.kite-desktop-theme-picker')).toBeInTheDocument();
    expect(document.querySelector('.kite-desktop-theme-picker .sk-theme-toggle')).toBeInTheDocument();
    expect(document.querySelector('.kite-desktop-account-menu .account-menu-trigger')).toBeInTheDocument();
    expect(document.querySelectorAll('.account-menu-trigger')).toHaveLength(1);
    expect(screen.queryByText('Trading mobile navigation')).not.toBeInTheDocument();
    expect(screen.queryByRole('button',{name:'Europe theme'})).toBeNull();
  });

  it('mounts the mobile account control instead of a second desktop avatar', () => {
    const original = window.matchMedia;
    const matches = vi.fn((query:string) => ({
      matches: query === '(max-width: 900px)',
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
    Object.defineProperty(window, 'matchMedia', {configurable:true,writable:true,value:matches});
    try {
      render(<SimpleTerminal />);
      expect(document.querySelector('.kite-desktop-account-menu')).toBeNull();
      expect(screen.getByText('Trading mobile navigation')).toBeInTheDocument();
    } finally {
      Object.defineProperty(window, 'matchMedia', {configurable:true,writable:true,value:original});
    }
  });

  it('does not throw when closing the account menu without native dialog methods', () => {
    // JSDOM lacks HTMLDialogElement.showModal/close by default.
    // This previously produced an unhandled exception during Home navigation,
    // causing Vitest to fail even though every assertion passed.
    render(<SimpleTerminal />);
    const menu=document.querySelector<HTMLDialogElement>('dialog.account-menu');
    expect(menu).not.toBeNull();
    expect(menu).toHaveAttribute('aria-label','Account and navigation');
    fireEvent.click(screen.getByRole('button',{name:'Menu'}));
    expect(menu).toHaveAttribute('open');
    expect(() => fireEvent(window,new Event('sterling-home'))).not.toThrow();
    expect(menu).not.toHaveAttribute('open');
  });

  it('cycles in the chosen order and only through selected workspaces', () => {
    useExperienceOptions.getState().update({
      spectrumOrder:['tv','kite','simulation','radio'],spectrumVisible:{kite:true,simulation:false,tv:true,radio:false},
    });
    render(<SimpleTerminal />);
    fireEvent.click(screen.getByTestId('spectrum-cycle-switch'));
    expect(screen.getByTestId('fake-tv-content')).toBeInTheDocument();
    fireEvent.click(screen.getByTestId('spectrum-cycle-switch'));
    expect(screen.queryByTestId('fake-tv-content')).toBeNull();
    expect(useViewStore.getState().view).toBe('live');
  });

  it('renders every active workspace as a label, not a button, in separate layout', () => {
    useExperienceOptions.getState().update({
      spectrumLayout:'separate',spectrumOrder:['tv','kite','simulation','radio'],
    });
    render(<SimpleTerminal />);
    const controls=Array.from(document.querySelectorAll('.sterling-header-row > .mobile-view-toggle'))
      .map(node=>node.textContent);
    // Default TV/Radio labels display as Space/Echo; KITE displays as Kite.
    expect(controls).toEqual(['Space','Arc','Simulation','Echo']);
    const current = (id: string) => {
      const node=screen.getByTestId(`spectrum-${id}-tab`);
      expect(node.tagName).toBe('SPAN');
      expect(node).toHaveAttribute('aria-current','page');
      expect(screen.queryByRole('button',{name:node.textContent||''})).toBeNull();
    };
    current('kite');
    fireEvent.click(screen.getByTestId('spectrum-simulation-tab'));
    expect(useViewStore.getState().view).toBe('simulation');
    current('simulation');
    fireEvent.click(screen.getByTestId('spectrum-tv-tab'));
    expect(screen.getByTestId('fake-tv-content')).toBeInTheDocument();
    current('tv');
    fireEvent.click(screen.getByTestId('spectrum-radio-tab'));
    expect(screen.getByTestId('fake-radio-content')).toBeInTheDocument();
    current('radio');
    fireEvent.click(screen.getByTestId('spectrum-kite-tab'));
    expect(screen.getByTestId('kite-trading-docks')).toBeVisible();
    current('kite');
  });

  it('opens configured KITE Home from TV and dismisses overlays', () => {
    useExperienceOptions.getState().update({spectrumLayout:'separate'});
    render(<SimpleTerminal />);
    fireEvent.click(screen.getByTestId('spectrum-tv-tab'));
    const homeClose=vi.fn();
    window.addEventListener('sterling-home',homeClose);
    fireEvent.click(screen.getByRole('button',{name:'SterlingHQ Home'}));
    expect(homeClose).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId('kite-trading-docks')).toBeVisible();
    expect(useViewStore.getState().view).toBe('live');
    window.removeEventListener('sterling-home',homeClose);
  });

  it('returns from a media page to the configured section using the close control',()=>{
    useExperienceOptions.getState().update({spectrumHome:'kite',spectrumLayout:'separate'});
    render(<SimpleTerminal/>);
    fireEvent.click(screen.getByTestId('spectrum-tv-tab'));
    const navigated=vi.fn();window.addEventListener('kite-nav-click',navigated);
    const close=document.querySelector<HTMLButtonElement>('button[aria-label="Close page and return to configured home"]')!;
    expect(close).not.toBeNull();fireEvent.click(close);
    expect(screen.queryByTestId('fake-tv-content')).toBeNull();
    expect(navigated.mock.calls.at(-1)?.[0].detail).toBe('pcr');
    expect(screen.queryByRole('button',{name:'Close page and return to configured home'})).toBeNull();
    window.removeEventListener('kite-nav-click',navigated);
  });

  it('does not open hidden KITE after refresh when only TV and Radio are selected', () => {
    useExperienceOptions.getState().update({
      spectrumHome:'kite',
      spectrumVisible:{kite:false,simulation:false,tv:true,radio:true},
      spectrumOrder:['tv','radio','kite','simulation'],
    });
    // Simulates loading the settings again from persistent browser storage.
    useExperienceOptions.setState({ options: readExperienceOptions() });
    render(<SimpleTerminal />);
    expect(screen.getByTestId('fake-tv-content')).toBeInTheDocument();
    expect(screen.queryByTestId('spectrum-kite-tab')).toBeNull();
    expect(screen.getByTestId('spectrum-active-label')).toHaveTextContent('Space');
    expect(screen.getByTestId('spectrum-active-label').tagName).toBe('SPAN');
    expect(screen.queryByRole('button',{name:'Space'})).toBeNull();
    // Arc is disabled: the brand action must return to configured media Home.
    fireEvent.click(screen.getByRole('button',{name:'SterlingHQ configured home'}));
    expect(screen.getByTestId('fake-tv-content')).toBeInTheDocument();
  });

  it('leaves Kite when restored settings disable trading after mount', () => {
    render(<SimpleTerminal />);
    act(() => useExperienceOptions.getState().update({
      spectrumVisible:{kite:false,simulation:false,tv:true,radio:true},
      spectrumHome:'radio',
    }));
    expect(screen.getByTestId('fake-radio-content')).toBeInTheDocument();
    expect(screen.queryByTestId('kite-trading-docks')).toBeNull();
  });

  it('uses the Radio header tab and can set Radio as Home', () => {
    useExperienceOptions.getState().update({spectrumHome:'radio',spectrumLayout:'separate'});
    render(<SimpleTerminal />);
    expect(screen.getByTestId('fake-radio-content')).toBeInTheDocument();
    // The STERLING logo always opens KITE while KITE is enabled, whatever Home is set to.
    fireEvent.click(screen.getByRole('button',{name:'SterlingHQ Home'}));
    expect(screen.getByTestId('kite-trading-docks')).toBeVisible();
    fireEvent.click(screen.getByTestId('spectrum-radio-tab'));
    expect(screen.getByTestId('fake-radio-content')).toBeInTheDocument();
    expect(screen.getByRole('button',{name:'Radio display settings'})).toBeInTheDocument();
    expect(screen.getByRole('button',{name:'Search radio stations'})).toBeInTheDocument();
  });

  it('keeps one compact media settings menu with the single Library skin',()=>{
    useExperienceOptions.getState().update({spectrumHome:'tv',spectrumLayout:'separate'});
    const {container}=render(<SimpleTerminal />);
    expect(container.querySelector('[data-tv-theme]')).toHaveAttribute('data-tv-theme','library');
    const settings=screen.getByRole('button',{name:'TV display settings'});
    expect(settings).toHaveAttribute('aria-expanded','false');
    fireEvent.click(settings);
    expect(screen.queryAllByRole('menuitemradio')).toHaveLength(0);
    fireEvent.click(screen.getByRole('menuitem',{name:/Default channel/}));
    expect(settings).toHaveAttribute('aria-expanded','false');
    fireEvent.click(screen.getByRole('button',{name:'Search TV channels'}));
    const input=screen.getByRole('combobox',{name:'Search TV channels'});
    fireEvent.change(input,{target:{value:'BBC'}});
    expect(input).toHaveValue('BBC');
  });

  it('uses a configured TV landing tab and home setting', () => {
    useExperienceOptions.getState().update({spectrumHome:'tv',spectrumLayout:'separate'});
    render(<SimpleTerminal />);
    expect(screen.getByTestId('fake-tv-content')).toBeInTheDocument();
    // TV is where the app starts; the STERLING logo opens KITE from TV.
    fireEvent.click(screen.getByRole('button',{name:'SterlingHQ Home'}));
    expect(screen.getByTestId('kite-trading-docks')).toBeVisible();
  });

  it('keeps mobile Back in Echo even when the browser history points to TV',()=>{
    vi.stubGlobal('innerWidth',390);
    useExperienceOptions.getState().update({spectrumHome:'radio',spectrumLayout:'separate'});
    render(<SimpleTerminal/>);
    expect(screen.getByTestId('fake-radio-content')).toBeInTheDocument();
    act(()=>{
      window.history.replaceState({},'','/tv');
      fireEvent.popState(window);
    });
    expect(screen.getByTestId('fake-radio-content')).toBeInTheDocument();
    expect(screen.queryByTestId('fake-tv-content')).toBeNull();
    expect(window.location.pathname).toBe('/');
    vi.unstubAllGlobals();
  });

  it('phone Back stays in TV after switching from Echo in Spectrum mode',()=>{
    vi.stubGlobal('innerWidth',390);
    useExperienceOptions.getState().update({spectrumLayout:'separate',spectrumHome:'radio'});
    render(<SimpleTerminal/>);
    expect(screen.getByTestId('fake-radio-content')).toBeInTheDocument();
    fireEvent.click(screen.getByTestId('spectrum-tv-tab'));
    expect(screen.getByTestId('fake-tv-content')).toBeInTheDocument();
    const back=vi.fn();window.addEventListener('sterling-tv-command',back);
    act(()=>{
      window.history.replaceState({sterlingMediaBoundary:'radio:previous'},'','/radio');
      fireEvent.popState(window);
    });
    expect(screen.getByTestId('fake-tv-content')).toBeInTheDocument();
    expect(screen.queryByTestId('fake-radio-content')).toBeNull();
    expect(window.location.pathname).toBe('/');
    expect(back).toHaveBeenCalledTimes(1);
    window.removeEventListener('sterling-tv-command',back);
    vi.unstubAllGlobals();
  });

  it('routes mobile Home events to the same setting', () => {
    useExperienceOptions.getState().update({spectrumHome:'tv',spectrumLayout:'separate'});
    render(<SimpleTerminal />);
    fireEvent.click(screen.getByTestId('spectrum-kite-tab'));
    fireEvent(window,new Event('sterling-go-home'));
    expect(screen.getByTestId('fake-tv-content')).toBeInTheDocument();
  });

  it('starts authorized Simulation Home using the existing view store', () => {
    useExperienceOptions.getState().update({spectrumHome:'simulation'});
    render(<SimpleTerminal />);
    expect(useViewStore.getState().view).toBe('simulation');
  });

  it('prevents losing unsaved settings on workspace switch', () => {
    useExperienceOptions.getState().update({spectrumLayout:'separate'});
    render(<SimpleTerminal />);
    setDraftDirty('settings',true);
    const confirm=vi.spyOn(window,'confirm').mockReturnValue(false);
    fireEvent.click(screen.getByTestId('spectrum-tv-tab'));
    expect(confirm).toHaveBeenCalledTimes(1);
    expect(screen.queryByTestId('fake-tv-content')).toBeNull();
  });
});


describe('live-account notification and session visibility', () => {
  it.each(['tv', 'radio'] as const)('opens a signal notification in KITE even when %s is home', (home) => {
    useExperienceOptions.getState().update({spectrumHome: home});
    window.history.replaceState({}, '', '/?view=live&notification=signals');
    render(<SimpleTerminal />);
    expect(screen.getByRole('tabpanel', {name: 'Arc workspace'})).toBeVisible();
    expect(screen.queryByRole('tabpanel', {name: /TV workspace|Radio workspace/})).toBeNull();
    expect(screen.queryByTestId('global-kite-session')).toBeNull();
    expect(useViewStore.getState().view).toBe('live');
  });
  it('keeps the removed header session badge absent in every workspace', () => {
    render(<SimpleTerminal />);
    expect(screen.queryByTestId('global-kite-session')).toBeNull();
    fireEvent.click(screen.getByTestId('spectrum-cycle-switch'));
    expect(screen.queryByTestId('global-kite-session')).toBeNull();
  });
});


describe('phone header matches the restored page and visible pane', () => {
  const title = () => document.querySelector('.sterling-mobile-current-section');
  it.each(['positions', 'orders', 'holdings'])('restores the saved %s header over configured PCR', (nav) => {
    sessionStorage.setItem('sterling.page.workspace.nav', JSON.stringify(nav));
    render(<SimpleTerminal />);
    expect(title()).toHaveTextContent(nav.charAt(0).toUpperCase()+nav.slice(1));
  });
  it.each(['Signals', 'Watchlist', 'Terminal'])('receives the initial child %s pane title', (pane) => {
    mobileTitleFixture.initial = pane;
    render(<SimpleTerminal />);
    expect(title()).toHaveTextContent(pane);
  });
  it('shows a detail title then returns to the actual selected section', () => {
    sessionStorage.setItem('sterling.page.workspace.nav', JSON.stringify('positions'));
    render(<SimpleTerminal />);
    fireEvent(window, new CustomEvent('kite-mobile-pane-title', {detail:'ICICIBANK · Chart'}));
    expect(title()).toHaveTextContent('ICICIBANK · Chart');
    fireEvent(window, new CustomEvent('kite-mobile-pane-title', {detail:''}));
    expect(title()).toHaveTextContent('Positions');
  });
  it('clears a previous pane title on page navigation', () => {
    render(<SimpleTerminal />);
    fireEvent(window, new CustomEvent('kite-mobile-pane-title', {detail:'Signals'}));
    expect(title()).toHaveTextContent('Signals');
    fireEvent(window, new CustomEvent('kite-nav-click', {detail:'orders'}));
    expect(title()).toHaveTextContent('Orders');
  });
  it.each(['?notification=alerts&view=simulation', '?notification=alerts'])('ignores an unrelated notification scope %s', (query) => {
    sessionStorage.setItem('sterling.page.workspace.nav', JSON.stringify('orders'));
    window.history.replaceState({}, '', '/'+query);
    render(<SimpleTerminal />);
    expect(title()).toHaveTextContent('Orders');
  });
  it('keeps an explicit live notification ahead of a saved page', () => {
    sessionStorage.setItem('sterling.page.workspace.nav', JSON.stringify('orders'));
    window.history.replaceState({}, '', '/?notification=alerts&view=live');
    render(<SimpleTerminal />);
    expect(title()).toHaveTextContent('Positions');
  });
});

it('changes interface mode without remounting the trading workspace',()=>{
  render(<SimpleTerminal kiteOnly/>);
  const docks=screen.getByTestId('kite-trading-docks');
  expect(screen.getByRole('tabpanel',{name:'Arc workspace'})).toBeVisible();
  act(()=>useAppearance.getState().update({interfaceGuidelines:true}));
  expect(screen.getByRole('main',{name:'Arc workspace'})).toBeVisible();
  expect(screen.getByTestId('kite-trading-docks')).toBe(docks);
  act(()=>useAppearance.getState().update({interfaceGuidelines:false}));
  expect(screen.getByRole('tabpanel',{name:'Arc workspace'})).toBeVisible();
  expect(screen.getByTestId('kite-trading-docks')).toBe(docks);
});
