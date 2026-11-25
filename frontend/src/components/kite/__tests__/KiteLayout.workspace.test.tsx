import {useKiteSettings} from '../../../store/useKiteSettings';
import {StellarRail} from '../../stellar/StellarRail';
import {useAppearance,DEFAULT_APPEARANCE} from '../../../appearance/store';
import {useStore} from '../../../store/useStore';
vi.mock('../board/TodaySignalPriority',()=>({
  TodaySignalPriorityProvider:({children}:any)=>children,
  TODAY_STRATEGIES:['SuperTrend','Snapback','Gamma-Unwind','EMA Trend'],
  useTodaySignalPriority:()=>({
    day:'2026-11-03',olderReady:true,replay:false,
    stages:{SuperTrend:'ready',Snapback:'ready','Gamma-Unwind':'ready','EMA Trend':'ready'},
  }),
}));
import {recordDiagnostic} from '../../../lib/diagnostics';
import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import '@testing-library/jest-dom/vitest';
import { EngineTerminal, TERMINAL_MODE_KEY } from '../EngineTerminal';
import { KiteLayout } from '../KiteLayout';
import { WORKSPACE_LAYOUT_KEY } from '../workspaceLayout';
import {readExperienceOptions,useExperienceOptions,EXPERIENCE_KEY} from '../../../store/useExperienceOptions';

// KiteLayout reads useQueryClient() directly (to invalidate the signals query
// on scan-state edges), so it needs a real QueryClientProvider ancestor even
// though useEngineActivity itself is mocked below.
function renderTerminal() {
  const qc = new QueryClient();
  // A fresh element on every render: React skips re-rendering an identical one,
  // so reusing it would never re-read the mocked activity.
  const ui = () => <QueryClientProvider client={qc}><EngineTerminal /></QueryClientProvider>;
  const result = render(ui());
  return { ...result, rerenderTerminal: () => result.rerender(ui()) };
}
function renderLayout(componentProps: typeof props) {
  const qc = new QueryClient();
  return render(<QueryClientProvider client={qc}><KiteLayout {...componentProps} /></QueryClientProvider>);
}

let mockTerminalActivity: any;
vi.mock('../../../hooks/useSterlingKiteEngine', () => ({
  useEngineActivity: () => ({ data: mockTerminalActivity }),
  useEngineServerLogs: () => ({ data: undefined }),
}));
vi.mock('../../../store/useLiveSignalCount', () => ({
  useLiveSignalCount: (selector: (state: { count: number }) => unknown) => selector({ count: 27 }),
}));
// The footer now carries broker and per-strategy state, which reaches for every
// engine's hook. None of that is under test here, and this file is about the
// workspace, so the strip is stubbed rather than each of its six hooks mocked.
vi.mock('../KiteFooterStatus', () => ({ KiteFooterStatus: () => <div data-testid="footer-status" /> }));
vi.mock('../KiteFooterPnl',()=>({
  KiteFooterPnl:({compact,onOpenPositions}:{compact?:boolean;onOpenPositions:()=>void})=>
    compact?<button type="button" data-testid="mobile-live-pnl" onClick={onOpenPositions}>Live P&amp;L —</button>:null,
}));
vi.mock('../MobileFooterToggle',()=>({MobileFooterToggle:({expanded,onToggle}:{expanded:boolean;onToggle:()=>void})=>
  <button type="button" data-testid="mobile-footer-toggle" aria-label={expanded?'Hide footer':'Show footer'}
    aria-expanded={expanded} onClick={onToggle}>Status</button>}));

const props = {
  activeNav: 'dashboard' as const,
  onNavClick: vi.fn(),
  sidebar: <div>watchlist body</div>,
  rightSidebar: <div>signals body</div>,
  bottomBar: <div>terminal body</div>,
  centerTopBar: <div>ticker strip</div>,
  content: <div>dashboard body</div>,
};

beforeEach(() => {
  mockTerminalActivity = undefined;
  props.onNavClick.mockClear();
  useKiteSettings.setState({defaultSection:'dashboard'});
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:''});
  localStorage.clear();sessionStorage.clear();
  useExperienceOptions.setState({options:readExperienceOptions()});
  vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
    callback(0);
    return 1;
  });
  vi.stubGlobal('cancelAnimationFrame', vi.fn());
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('KiteLayout advanced workspace', () => {
  it('gives Pull Requests the whole workspace and restores trading docks without changing the saved layout', () => {
    const qc=new QueryClient();
    const ui=(activeNav:'pr-report'|'dashboard')=><QueryClientProvider client={qc}><KiteLayout {...props} activeNav={activeNav} content={<div>delivery body</div>}/></QueryClientProvider>;
    const result=render(ui('pr-report'));
    expect(screen.getByText('delivery body')).toBeVisible();
    expect(screen.queryByText('watchlist body')).toBeNull();
    expect(screen.queryByText('signals body')).toBeNull();
    expect(screen.queryByText('ticker strip')).toBeNull();
    const saved=localStorage.getItem(WORKSPACE_LAYOUT_KEY);
    result.rerender(ui('dashboard'));
    expect(screen.getByText('watchlist body')).toBeVisible();
    expect(screen.getByText('signals body')).toBeVisible();
    expect(localStorage.getItem(WORKSPACE_LAYOUT_KEY)).toBe(saved);
    qc.clear();
  });
  it('gives all four panes independent window controls', () => {
    renderLayout(props);

    for (const title of ['Watchlist', 'Dashboard', 'Signals', 'Terminal']) {
      expect(screen.getByLabelText(`${title} pane`)).toBeInTheDocument();
      expect(screen.getByRole('button', { name: `Minimize ${title}` })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: `Half screen ${title}` })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: `Maximize ${title}` })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: `Full screen ${title}` })).toBeInTheDocument();
    }
    expect(screen.queryByTitle('Show / hide left sidebar')).not.toBeInTheDocument();
    expect(screen.queryByText('All panes active')).not.toBeInTheDocument();
  });

  it('prevents outer scrolling on dashboard pane so bottom docks remain fixed', () => {
    renderLayout(props);
    const dashboardPane = screen.getByLabelText('Dashboard pane');
    const contentWrapper = dashboardPane.querySelector('div[style*="overflow: hidden"]');
    expect(contentWrapper).toBeInTheDocument();
  });

  it('minimizes into the dock and restores without changing the pane slot', () => {
    renderLayout(props);
    fireEvent.click(screen.getByRole('button', { name: 'Minimize Watchlist' }));

    expect(screen.queryByLabelText('Watchlist pane')).not.toBeInTheDocument();
    expect(screen.getByLabelText('Minimized panes and Kite broker status')).toHaveStyle({ overflowX: 'auto' });
    const restore = screen.getByTitle('Restore Watchlist');
    expect(restore).toBeInTheDocument();
    fireEvent.click(restore);

    expect(screen.getByLabelText('Watchlist pane')).toBeInTheDocument();
    const saved = JSON.parse(localStorage.getItem(WORKSPACE_LAYOUT_KEY)!);
    expect(saved.slots.left).toBe('watchlist');
    expect(saved.minimized).toEqual([]);
  });

  it('restores every minimized pane in one click while keeping individual restore controls', () => {
    renderLayout(props);

    for (const title of ['Watchlist', 'Dashboard', 'Signals', 'Terminal']) {
      fireEvent.click(screen.getByRole('button', { name: `Minimize ${title}` }));
    }

    expect(screen.getByRole('button', { name: 'Restore all panes' })).toBeInTheDocument();
    for (const title of ['Watchlist', 'Dashboard', 'Signals', 'Terminal']) {
      expect(screen.getByTitle(`Restore ${title}`)).toBeInTheDocument();
    }

    fireEvent.click(screen.getByRole('button', { name: 'Restore all panes' }));

    expect(screen.getAllByLabelText(/pane$/)).toHaveLength(4);
    expect(screen.queryByText('All panes active')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Restore all panes' })).not.toBeInTheDocument();
    expect(localStorage.getItem(TERMINAL_MODE_KEY)).toBe('normal');
    expect(JSON.parse(localStorage.getItem(WORKSPACE_LAYOUT_KEY)!).minimized).toEqual([]);
  });

  it('supports half, maximize, fullscreen, restore, and Escape focus flows', () => {
    renderLayout(props);

    fireEvent.click(screen.getByRole('button', { name: 'Half screen Dashboard' }));
    expect(screen.getByRole('button', { name: 'Restore Dashboard' })).toBeInTheDocument();
    expect(screen.getAllByLabelText(/pane$/)).toHaveLength(4);

    fireEvent.click(screen.getByRole('button', { name: 'Maximize Dashboard' }));
    expect(screen.getAllByLabelText(/pane$/)).toHaveLength(1);
    expect(screen.getByLabelText('Dashboard pane')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Full screen Dashboard' }));
    expect(screen.getByLabelText('Dashboard pane').parentElement).toHaveStyle({ position: 'fixed' });

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.getAllByLabelText(/pane$/)).toHaveLength(4);
  });

  it('repositions by swapping panes through visible dock targets', () => {
    renderLayout(props);
    const pane = screen.getByLabelText('Signals pane');
    const handle = within(pane).getByTitle(/Drag to reposition/);
    const values: Record<string, string> = {};
    const dataTransfer = {
      effectAllowed: 'none',
      dropEffect: 'none',
      setData: (type: string, value: string) => { values[type] = value; },
      getData: (type: string) => values[type] ?? '',
    };

    fireEvent.dragStart(handle, { dataTransfer });
    expect(screen.getByLabelText('Pane drop targets')).toBeInTheDocument();
    fireEvent.drop(screen.getByRole('button', { name: 'Left dock' }), { dataTransfer });

    const saved = JSON.parse(localStorage.getItem(WORKSPACE_LAYOUT_KEY)!);
    expect(saved.slots.left).toBe('signals');
    expect(saved.slots.right).toBe('watchlist');
    expect(screen.queryByLabelText('Pane drop targets')).not.toBeInTheDocument();
  });

  it('consolidates presets, reset, restore-all, and locking in one menu', () => {
    renderLayout(props);
    fireEvent.click(screen.getByRole('button', { name: 'Minimize Terminal' }));
    fireEvent.click(screen.getByRole('button', { name: 'Layout' }));

    expect(screen.getByRole('dialog', { name: 'Workspace layout menu' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Classic/ }));
    let saved = JSON.parse(localStorage.getItem(WORKSPACE_LAYOUT_KEY)!);
    expect(saved.sizes).toEqual({ left: 420, right: 1290, bottom: 220 });
    expect(saved.minimized).toEqual([]);
    expect(localStorage.getItem(TERMINAL_MODE_KEY)).toBe('normal');
    expect(screen.getByLabelText('Terminal pane')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Layout' }));
    fireEvent.click(screen.getByRole('button', { name: /Chart focus/ }));
    saved = JSON.parse(localStorage.getItem(WORKSPACE_LAYOUT_KEY)!);
    expect(saved.sizes).toEqual({ left: 280, right: 720, bottom: 220 });
    expect(saved.slots).toEqual({ left: 'terminal', center: 'dashboard', right: 'signals', bottom: 'watchlist' });
    expect(saved.minimized).toEqual(['terminal']);
    expect(localStorage.getItem(TERMINAL_MODE_KEY)).toBe('minimized');
    expect(screen.getByLabelText('Dashboard pane').parentElement).toHaveAttribute('data-workspace-slot', 'center');
    expect(screen.getByLabelText('Watchlist pane').parentElement).toHaveAttribute('data-workspace-slot', 'bottom');
    expect(screen.getByLabelText('Signals pane').parentElement).toHaveAttribute('data-workspace-slot', 'right');
    expect(screen.queryByLabelText('Terminal pane')).not.toBeInTheDocument();
    expect(screen.getByTitle('Restore Terminal')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Layout' }));
    fireEvent.click(screen.getByRole('button', { name: 'Lock pane movement' }));
    saved = JSON.parse(localStorage.getItem(WORKSPACE_LAYOUT_KEY)!);
    expect(saved.locked).toBe(true);
    expect(within(screen.getByLabelText('Watchlist pane')).getByTitle('Layout locked')).toBeInTheDocument();
  });

  it('offers direct visibility controls for each dock in the footer Layout menu', () => {
    renderLayout(props);
    fireEvent.click(screen.getByRole('button', { name: 'Layout' }));
    const menu = screen.getByRole('dialog', { name: 'Workspace layout menu' });
    fireEvent.click(within(menu).getByRole('button', { name: 'Minimize Signals dock' }));
    expect(screen.getByTitle('Restore Signals')).toBeInTheDocument();
    fireEvent.click(within(menu).getByRole('button', { name: 'Restore Signals dock' }));
    expect(screen.getByLabelText('Signals pane')).toBeInTheDocument();
  });

  it('places Layout immediately before the live engine status group', () => {
    renderLayout(props);

    const status = screen.getByLabelText('Workspace and engine status');
    const layoutButton = within(status).getByRole('button', { name: 'Layout' });
    const live = within(status).getByText('27 setups');

    expect(status.firstElementChild).toContainElement(layoutButton);
    expect(layoutButton.compareDocumentPosition(live) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it('keeps the legacy terminal event contract for chart-open auto minimization', () => {
    renderLayout(props);

    act(() => window.dispatchEvent(new CustomEvent('kite-terminal-mode', { detail: 'minimized' })));
    expect(screen.queryByLabelText('Terminal pane')).not.toBeInTheDocument();
    expect(screen.getByTitle('Restore Terminal')).toBeInTheDocument();

    act(() => window.dispatchEvent(new CustomEvent('kite-terminal-mode', { detail: 'full' })));
    expect(screen.getByLabelText('Terminal pane').parentElement).toHaveStyle({ position: 'fixed' });

    act(() => window.dispatchEvent(new CustomEvent('kite-terminal-mode', { detail: 'normal' })));
    expect(screen.getAllByLabelText(/pane$/)).toHaveLength(4);
  });

});

describe('Compact screenshot-style terminal console', () => {
  it('renders dense timestamp, source and event type columns', () => {
    mockTerminalActivity = { scanning: false, events: [
      { ts_ms: 1793357001674, kind: 'scan_start', message: 'Scanning new contracts' },
      { ts_ms: 1793357002674, kind: 'order_blocked', message: 'Risk control rejected entry' },
    ] };
    renderTerminal();
    const log = screen.getByRole('log', { name: 'SterlingHQ terminal events' });
    expect(within(log).getByText('Scanning new contracts')).toBeInTheDocument();
    expect(within(log).getByText('Risk control rejected entry')).toBeInTheDocument();
    // #345 folded the category column into the source/type tags.
    expect(within(log).getByText('Log')).toBeInTheDocument();
    expect(within(log).getByText('Warn')).toBeInTheDocument();
    expect(within(log).getAllByText('System')).toHaveLength(2);
    expect(within(log).getAllByTitle('Event time (IST)')).toHaveLength(2);
  });

  it('filters warning and error rows without affecting server history', () => {
    mockTerminalActivity = { scanning: false, events: [
      { ts_ms: 101, kind: 'info', message: 'Informational event' },
      { ts_ms: 102, kind: 'order_blocked', message: 'Warning event' },
      { ts_ms: 103, kind: 'order_failed', message: 'Error event' },
    ] };
    renderTerminal();
    const severity = screen.getByLabelText('Log severity');
    fireEvent.click(severity);
    fireEvent.click(within(screen.getByRole('listbox',{name:'Log severity'})).getByRole('option',{name:'Warnings'}));
    expect(screen.getByText('Warning event')).toBeInTheDocument();
    expect(screen.queryByText('Informational event')).not.toBeInTheDocument();
    expect(screen.queryByText('Error event')).not.toBeInTheDocument();
    fireEvent.click(severity);
    fireEvent.click(within(screen.getByRole('listbox',{name:'Log severity'})).getByRole('option',{name:'Errors'}));
    expect(screen.getByText('Error event')).toBeInTheDocument();
    expect(screen.queryByText('Warning event')).not.toBeInTheDocument();
    fireEvent.click(severity);
    fireEvent.click(within(screen.getByRole('listbox',{name:'Log severity'})).getByRole('option',{name:'All levels'}));
    expect(screen.getByText('Informational event')).toBeInTheDocument();
    expect(screen.getByText('Warning event')).toBeInTheDocument();
  });

  it('Clear hides historical rows locally while newer events still appear', () => {
    mockTerminalActivity = { scanning: false, events: [
      { ts_ms: 300, kind: 'info', message: 'Old event' },
    ] };
    const view = renderTerminal();
    fireEvent.click(screen.getByRole('button', { name: 'Clear terminal display' }));
    expect(screen.queryByText('Old event')).not.toBeInTheDocument();
    mockTerminalActivity = { scanning: false, events: [
      { ts_ms: 300, kind: 'info', message: 'Old event' },
      { ts_ms: 301, kind: 'info', message: 'Fresh event' },
    ] };
    view.rerenderTerminal();
    expect(screen.getByText('Fresh event')).toBeInTheDocument();
    expect(screen.queryByText('Old event')).not.toBeInTheDocument();
  });

});

describe('EngineTerminal workspace synchronization', () => {
  it('mounts only the latest 120 log lines, with a recoverable full history', () => {
    mockTerminalActivity = {
      scanning: false,
      events: Array.from({ length: 300 }, (_, i) => ({
        ts_ms: i + 1,
        kind: 'info',
        message: `perf-entry-${i}`,
      })),
    };
    renderTerminal();
    expect(screen.getByText('perf-entry-299')).toBeInTheDocument();
    expect(screen.queryByText('perf-entry-0')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Show older terminal entries' }));
    expect(screen.getByText('perf-entry-100')).toBeInTheDocument();
    expect(screen.queryByText('perf-entry-0')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Show older terminal entries' }));
    expect(screen.getByText('perf-entry-0')).toBeInTheDocument();
  });

  it('switches log sources and returns to the engine-only view', () => {
    recordDiagnostic('INFO', 'Log shortcut fixture');
    renderTerminal();
    const source = screen.getByLabelText('Log source');
    fireEvent.click(source);
    expect(within(screen.getByRole('listbox',{name:'Log source'})).getByRole('option', { name: 'Backend' })).toBeVisible();
    fireEvent.click(within(screen.getByRole('listbox',{name:'Log source'})).getByRole('option', { name: 'App' }));
    expect(screen.getByText('Log shortcut fixture')).toBeInTheDocument();
    fireEvent.click(source);
    fireEvent.click(within(screen.getByRole('listbox',{name:'Log source'})).getByRole('option', { name: 'System' }));
    expect(screen.queryByText('Log shortcut fixture')).not.toBeInTheDocument();
  });
  it('opens diagnostics separately and filters frontend severity', () => {
    recordDiagnostic('DEBUG','Diagnostic debug fixture');
    recordDiagnostic('ERROR','Diagnostic error fixture');
    renderTerminal();
    const capture = screen.getByRole('button',{name:'Toggle diagnostics capture'});
    fireEvent.click(capture);
    expect(capture).toHaveAttribute('aria-pressed','true');
    fireEvent.click(screen.getByRole('button',{name:'Log source'}));
    fireEvent.click(within(screen.getByRole('listbox',{name:'Log source'})).getByRole('option',{name:'App'}));
    fireEvent.click(screen.getByRole('button',{name:'Log severity'}));
    fireEvent.click(within(screen.getByRole('listbox',{name:'Log severity'})).getByRole('option',{name:'Errors'}));
    expect(screen.getByText('Diagnostic error fixture')).toBeInTheDocument();
    expect(screen.queryByText('Diagnostic debug fixture')).toBeNull();
    fireEvent.click(capture);
    expect(capture).toHaveAttribute('aria-pressed','false');
    expect(screen.queryByText('Diagnostic error fixture')).toBeNull();
  });
  it('re-reads normal mode after a minimized terminal is restored while unmounted', () => {
    // The dock owns minimize (#345); the console must re-read the saved mode on mount.
    localStorage.setItem(TERMINAL_MODE_KEY, 'minimized');
    const first = renderTerminal();
    expect(screen.getByTitle('Expand terminal')).toBeInTheDocument();
    first.unmount();

    localStorage.setItem(TERMINAL_MODE_KEY, 'normal');
    renderTerminal();

    expect(screen.getByText(/Waiting for background scan/)).toBeInTheDocument();
    expect(screen.queryByTitle('Expand terminal')).toBeNull();
  });
});

describe('mobile workspace', () => {
  it('restores the selected mobile pane on mount',()=>{
    vi.stubGlobal('innerWidth',390);
    sessionStorage.setItem('sterling.page.workspace.mobilePane','"signals"');
    renderLayout(props);
    expect(screen.getByRole('tab',{name:/^Signals$/})).toHaveAttribute('aria-selected','true');
    expect(screen.queryByRole('button',{name:/^Open replay$/})).toBeNull();
    expect(screen.getByRole('button',{name:'Show footer'})).toBeInTheDocument();
  });

  it('starts with Home, Signals, Watchlist and the collapsed status footer',()=>{
    vi.stubGlobal('innerWidth',390);
    renderLayout(props);
    expect(screen.getByRole('tab',{name:'Home'})).toBeInTheDocument();
    expect(screen.getByRole('tab',{name:'Signals'})).toBeInTheDocument();
    expect(screen.getByRole('tab',{name:'Watchlist'})).toBeInTheDocument();
    expect(screen.queryByRole('tab',{name:'Terminal'})).toBeNull();
    expect(screen.queryByRole('button',{name:'Open replay'})).toBeNull();
    expect(document.getElementById('sterling-mobile-footer')).toHaveStyle({display:'none'});
    fireEvent.click(screen.getByRole('button',{name:'Show footer'}));
    expect(document.getElementById('sterling-mobile-footer')).toHaveStyle({display:'flex'});
    expect(document.getElementById('sterling-mobile-footer')).toHaveStyle({flexWrap:'nowrap'});
    expect(screen.queryByRole('group',{name:'Choose and order bottom bar icons'})).toBeNull();
    expect(screen.queryByRole('dialog',{name:'Mobile bottom bar settings'})).toBeNull();
    expect(screen.getByRole('button',{name:'Bottom bar settings'})).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button',{name:'Hide footer'}));
    expect(document.getElementById('sterling-mobile-footer')).toHaveStyle({display:'none'});
  });

  it('keeps the same expanded footer and controls while moving between Home and Signals',()=>{
    vi.stubGlobal('innerWidth',390);
    renderLayout(props);
    const footer=document.getElementById('sterling-mobile-footer')!;
    const toggle=screen.getByTestId('mobile-footer-toggle');
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded','true');
    expect(footer).toHaveStyle({display:'flex'});
    const gear=screen.getByRole('button',{name:'Bottom bar settings'});
    expect(gear).toHaveAttribute('aria-haspopup','dialog');
    expect(gear).toHaveAttribute('aria-expanded','false');
    expect(screen.queryByRole('dialog',{name:'Mobile bottom bar settings'})).toBeNull();
    const home=screen.getByRole('tab',{name:'Home'});
    const signals=screen.getByRole('tab',{name:'Signals'});
    fireEvent.click(signals);
    expect(document.querySelector('.sterling-workspace-shell')).toHaveAttribute('data-mobile-pane','signals');
    expect(toggle).toHaveAttribute('aria-expanded','true');
    expect(footer).toHaveStyle({display:'flex'});
    expect(gear).toBeInTheDocument();
    expect(screen.queryByRole('dialog',{name:'Mobile bottom bar settings'})).toBeNull();
    fireEvent.click(home);
    expect(document.querySelector('.sterling-workspace-shell')).toHaveAttribute('data-mobile-pane','dashboard');
    expect(toggle).toHaveAttribute('aria-expanded','true');
    expect(footer).toHaveStyle({display:'flex'});
    fireEvent.click(signals);
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded','false');
    expect(footer).toHaveStyle({display:'none'});
  });

  it('opens settings only through the gear beside KITE and retains the compact footer',()=>{
    vi.stubGlobal('innerWidth',390);
    renderLayout(props);
    const footer=document.getElementById('sterling-mobile-footer')!;
    fireEvent.click(screen.getByRole('button',{name:'Show footer'}));
    expect(footer).toHaveStyle({display:'flex',flexWrap:'nowrap'});
    expect(screen.queryByText('Select, reorder and scroll your shortcuts. 3 enabled.')).toBeNull();
    const gear=screen.getByRole('button',{name:'Bottom bar settings'});
    const status=screen.getByTestId('footer-status');
    expect(status.nextElementSibling).toBe(gear);
    fireEvent.click(gear);
    const dialog=screen.getByRole('dialog',{name:'Mobile bottom bar settings'});
    expect(dialog).toHaveClass('kite-sheet-panel');
    expect(within(dialog).getByText('Bottom bar settings')).toBeInTheDocument();
    expect(within(dialog).getByRole('group',{name:'Choose and order bottom bar icons'})).toBeInTheDocument();
    expect(within(dialog).getByRole('slider',{name:'Bottom bar settings window height'})).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole('button',{name:'Close bottom bar settings'}));
    expect(screen.queryByRole('dialog',{name:'Mobile bottom bar settings'})).toBeNull();
    expect(footer).toHaveStyle({display:'flex'});
    fireEvent.click(screen.getByRole('button',{name:'Hide footer'}));
    expect(footer).toHaveStyle({display:'none'});
  });

  it('shows a separately persisted two-icon Live P&L option in the settings list',()=>{
    vi.stubGlobal('innerWidth',390);
    props.onNavClick.mockClear();
    renderLayout(props);
    const bar=document.querySelector('.mobile-pane-tabs')!;
    expect(bar).toHaveAttribute('data-pnl-enabled','false');
    expect(screen.queryByTestId('mobile-pnl-dock')).toBeNull();
    fireEvent.click(screen.getByRole('button',{name:'Show footer'}));
    fireEvent.click(screen.getByRole('button',{name:'Bottom bar settings'}));
    const dialog=screen.getByRole('dialog',{name:'Mobile bottom bar settings'});
    const list=within(dialog).getByRole('group',{name:'Choose and order bottom bar icons'});
    const checkbox=within(list).getByRole('checkbox',{name:'Show Live P&L in bottom bar'});
    expect(checkbox).not.toBeChecked();
    expect(within(list).getByText(/width of two icon slots/)).toBeInTheDocument();
    fireEvent.click(checkbox);
    expect(checkbox).toBeChecked();
    expect(JSON.parse(localStorage.getItem(EXPERIENCE_KEY)!).mobilePnlVisible).toBe(true);
    expect(bar).toHaveAttribute('data-pnl-enabled','true');
    const dock=screen.getByTestId('mobile-pnl-dock');
    expect(dock).toContainElement(screen.getByTestId('mobile-live-pnl'));
    expect(dock.parentElement).toBe(bar);
    expect(dock.previousElementSibling).toHaveClass('mobile-pane-shortcuts');
    fireEvent.click(within(dialog).getByRole('button',{name:'Close bottom bar settings'}));
    expect(screen.queryByRole('dialog',{name:'Mobile bottom bar settings'})).toBeNull();
    fireEvent.click(screen.getByTestId('mobile-live-pnl'));
    expect(props.onNavClick).toHaveBeenLastCalledWith('positions');
    fireEvent.click(screen.getByRole('button',{name:'Bottom bar settings'}));
    const again=screen.getByRole('dialog',{name:'Mobile bottom bar settings'});
    fireEvent.click(within(again).getByRole('button',{name:'Reset mobile bottom bar'}));
    expect(screen.queryByTestId('mobile-pnl-dock')).toBeNull();
    expect(bar).toHaveAttribute('data-pnl-enabled','false');
    expect(within(again).getByRole('checkbox',{name:'Show Live P&L in bottom bar'})).not.toBeChecked();
  });

  it('manages visibility, order, reset and >5 icon horizontal scroll from the footer',()=>{
    vi.stubGlobal('innerWidth',390);
    renderLayout(props);
    fireEvent.click(screen.getByRole('button',{name:'Show footer'}));
    expect(screen.queryByRole('group',{name:'Choose and order bottom bar icons'})).toBeNull();
    const gear=screen.getByRole('button',{name:'Bottom bar settings'});
    fireEvent.click(gear);
    const settingsDialog=screen.getByRole('dialog',{name:'Mobile bottom bar settings'});
    const settings=within(settingsDialog).getByRole('group',{name:'Choose and order bottom bar icons'});
    expect(gear).toHaveAttribute('aria-expanded','true');
    fireEvent.click(within(settings).getByRole('checkbox',{name:'Show Terminal in bottom bar'}));
    expect(screen.getByRole('tab',{name:'Terminal'})).toBeInTheDocument();
    const terminal=screen.getByRole('tab',{name:'Terminal'});
    const indicator=screen.getByTestId('mobile-footer-toggle');
    expect(terminal.compareDocumentPosition(indicator)&Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    fireEvent.click(within(settings).getByRole('button',{name:'Move Terminal up'}));
    const labels=within(screen.getByRole('tablist',{name:'Workspace panes'}))
      .getAllByRole('tab').map(tab=>tab.textContent);
    expect(labels.slice(0,4)).toEqual(['Home','Signals','Terminal','Watchlist']);
    for(const name of ['Orders','Positions','Holdings']){
      fireEvent.click(within(settings).getByRole('checkbox',{name:`Show ${name} in bottom bar`}));
    }
    expect(document.querySelector('.mobile-pane-tabs')).toHaveAttribute('data-scrollable','true');
    expect(screen.getByRole('tab',{name:'Orders'})).toBeInTheDocument();
    const stored=JSON.parse(localStorage.getItem(EXPERIENCE_KEY)!);
    expect(stored.mobileBarOrder.slice(0,4)).toEqual(['dashboard','signals','terminal','watchlist']);
    expect(stored.mobileBarHidden).not.toContain('terminal');
    fireEvent.click(within(settingsDialog).getByRole('button',{name:'Reset mobile bottom bar'}));
    expect(screen.queryByRole('tab',{name:'Terminal'})).toBeNull();
    expect(screen.queryByRole('tab',{name:'Orders'})).toBeNull();
    expect(document.querySelector('.mobile-pane-tabs')).toHaveAttribute('data-scrollable','false');
    fireEvent.click(within(settingsDialog).getByRole('button',{name:'Close bottom bar settings'}));
    expect(screen.queryByRole('dialog',{name:'Mobile bottom bar settings'})).toBeNull();
    expect(gear).toHaveAttribute('aria-expanded','false');
    expect(screen.getByRole('button',{name:'Hide footer'})).toBeInTheDocument();
  });

  it('opens search in a dismissible overlay without switching pages', () => {
    renderLayout(props);
    fireEvent(window,new CustomEvent('kite-open-watchlist-search'));
    expect(screen.getByRole('dialog',{name:'Search instruments'})).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button',{name:'Close search'}));
    expect(screen.queryByRole('dialog',{name:'Search instruments'})).toBeNull();
  });
  it('expands Terminal whenever its mobile tab is selected',()=>{
    vi.stubGlobal('innerWidth',390);
    useExperienceOptions.getState().update({
      mobileBarHidden:useExperienceOptions.getState().options.mobileBarHidden.filter(id=>id!=='terminal'),
    });
    renderLayout(props);
    const listener=vi.fn();window.addEventListener('kite-terminal-mode',listener);
    fireEvent.click(screen.getByRole('tab',{name:/^Terminal$/}));
    expect(listener.mock.calls[0][0].detail).toBe('normal');
    window.removeEventListener('kite-terminal-mode',listener);
  });
  it('Home requests the configured landing page', async () => {
    const {useKiteSettings}=await import('../../../store/useKiteSettings');
    vi.stubGlobal('innerWidth',390);
    useKiteSettings.setState({defaultSection:'pcr'});
    renderLayout(props);
    fireEvent.click(screen.getByRole('tab',{name:/^Home$/}));
    expect(props.onNavClick).toHaveBeenCalledWith('pcr');
    useKiteSettings.setState({defaultSection:'dashboard'});
  });
  it('reveals chart and detail content requested from another pane', () => {
    vi.stubGlobal('innerWidth', 390);
    renderLayout(props);
    fireEvent.click(screen.getByRole('tab', { name: /^Signals$/ }));
    act(() => window.dispatchEvent(new Event('kite-focus-main-pane')));
    expect(screen.getByText('dashboard body')).toBeVisible();
    expect(screen.getByRole('tab', { name: /^Home$/ })).toHaveAttribute('aria-selected', 'true');
  });
  it('uses one full-width pane at a time and keeps drafts mounted', () => {
    vi.stubGlobal('innerWidth', 390);
    renderLayout(props);
    const tabs = screen.getByRole('tablist', { name: 'Workspace panes' });
    expect(within(tabs).getByRole('tab', { name: 'Home' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.queryByRole('separator', { name: 'Resize right dock' })).not.toBeInTheDocument();
    fireEvent.click(within(tabs).getByRole('tab', { name: 'Signals' }));
    expect(screen.getByRole('tabpanel', { name: 'Signals' })).toBeVisible();
    expect(screen.getByText('dashboard body')).toBeInTheDocument();
    expect(screen.getByText('dashboard body')).not.toBeVisible();
    act(() => { window.dispatchEvent(new CustomEvent('kite-nav-click', {detail:'dashboard'})); });
    expect(within(tabs).getByRole('tab', {name:'Home'})).toHaveAttribute('aria-selected','true');
    fireEvent.click(within(tabs).getByRole('tab', { name: 'Watchlist' }));
    expect(screen.getByRole('tabpanel', { name: 'Watchlist' })).toBeVisible();
  });
  it('returns navigation to the page without replacing desktop pane preferences', () => {
    vi.stubGlobal('innerWidth', 390);
    const qc = new QueryClient();
    const { rerender } = render(<QueryClientProvider client={qc}><KiteLayout {...props}/></QueryClientProvider>);
    fireEvent.click(screen.getByRole('tab', { name: /^Signals$/ }));
    rerender(<QueryClientProvider client={qc}><KiteLayout {...props} activeNav="connect"/></QueryClientProvider>);
    expect(document.querySelector('.sterling-workspace-shell')).toHaveAttribute('data-mobile-pane','dashboard');
    expect(screen.getByRole('tab', {name:'Home'})).toHaveAttribute('aria-selected','false');
    expect(JSON.parse(localStorage.getItem(WORKSPACE_LAYOUT_KEY)!).minimized).toEqual([]);
  });
});

it('keeps phones in one pane without overwriting stored desktop preferences', async () => {
  const { useMobileExperience } = await import('../../../store/useMobileExperience');
  vi.stubGlobal('innerWidth', 390);
  useMobileExperience.setState({style:'full'});
  renderLayout(props);
  expect(screen.getByRole('tablist',{name:'Workspace panes'})).toBeTruthy();
  expect(useMobileExperience.getState().style).toBe('full');
  act(()=>useMobileExperience.setState({style:'app'}));
  expect(screen.getByRole('tablist',{name:'Workspace panes'})).toBeTruthy();
});


it('returns to Signals after closing a chart opened from search',()=>{
 vi.stubGlobal('innerWidth',390);
 sessionStorage.setItem('sterling.page.workspace.mobilePane','"signals"');
 const qc=new QueryClient();
 const view=render(<QueryClientProvider client={qc}><KiteLayout {...props}/></QueryClientProvider>);
 fireEvent(window,new Event('kite-open-watchlist-search'));
 view.rerender(<QueryClientProvider client={qc}><KiteLayout {...props} mainViewTitle="NIFTY chart"/></QueryClientProvider>);
 fireEvent(window,new Event('kite-focus-main-pane'));
 expect(screen.queryByRole('dialog',{name:'Search instruments'})).toBeNull();
 expect(screen.getByRole('tab',{name:'Home'})).toHaveAttribute('aria-selected','true');
 view.rerender(<QueryClientProvider client={qc}><KiteLayout {...props}/></QueryClientProvider>);
 expect(screen.getByRole('tab',{name:'Signals'})).toHaveAttribute('aria-selected','true');
});
it('returns to Watchlist when an order overlay closes',()=>{
 vi.stubGlobal('innerWidth',390);renderLayout(props);
 fireEvent.click(screen.getByRole('tab',{name:'Watchlist'}));
 fireEvent(window,new Event('sterling-order-window-open'));
 fireEvent.click(screen.getByRole('tab',{name:'Home'}));
 fireEvent(window,new Event('sterling-order-window-close'));
 expect(screen.getByRole('tab',{name:'Watchlist'})).toHaveAttribute('aria-selected','true');
});


it('reveals the main page when another desktop pane is maximized', () => {
  renderLayout(props);
  fireEvent.click(screen.getByRole('button', { name: 'Minimize Dashboard' }));
  fireEvent.click(screen.getByRole('button', { name: 'Maximize Signals' }));
  act(() => window.dispatchEvent(new Event('kite-focus-main-pane')));
  expect(screen.getByText('dashboard body')).toBeVisible();
  expect(screen.queryByTitle('Restore Dashboard')).toBeNull();
});

it('keeps mobile navigation on settings and restores Signals after leaving',()=>{
  vi.stubGlobal('innerWidth',390);
  const onNavClick=vi.fn();
  const qc=new QueryClient();
  const view=render(<QueryClientProvider client={qc}><KiteLayout {...props} activeNav="connect" onNavClick={onNavClick} sidebar={null} rightSidebar={null} bottomBar={null} content={<div>Settings</div>}/></QueryClientProvider>);
  expect(screen.getByRole('tablist',{name:'Workspace panes'})).toBeVisible();
  fireEvent.click(screen.getByRole('tab',{name:'Signals'}));
  expect(onNavClick).toHaveBeenCalledWith('dashboard');
  view.rerender(<QueryClientProvider client={qc}><KiteLayout {...props} onNavClick={onNavClick}/></QueryClientProvider>);
  expect(screen.getByRole('tab',{name:'Signals'})).toHaveAttribute('aria-selected','true');
});


it('consolidates Stellar workspace and Kite workflow links into one sidebar', async () => {
  vi.stubGlobal('innerWidth',1440);
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:'stellar',base:'light'});
  useStore.getState().setTheme('light');
  const choose=vi.fn();
  try {
    const qc=new QueryClient();
    const {container}=render(<QueryClientProvider client={qc}>
      <StellarRail current="kite" granted={['kite','radio','tv']} administrator={false}
        onNavigate={vi.fn()}/>
      <KiteLayout {...props} onNavClick={choose}/>
    </QueryClientProvider>);
    expect(container.querySelector('.sterling-workspace-shell > aside')).toBeNull();
    const sidebar=screen.getByTestId('stellar-navigation-rail');
    fireEvent.click(await within(sidebar).findByRole('button',{name:'Pinned Positions'}));
    expect(choose).toHaveBeenCalledWith('positions');
    expect(within(sidebar).getByRole('button',{name:'Echo'})).toBeInTheDocument();
    expect(within(sidebar).getByRole('button',{name:'Search and commands'})).toBeInTheDocument();
    expect(within(sidebar).getByRole('button',{name:'Customize workspace'})).toBeInTheDocument();
    expect(within(sidebar).getByRole('button',{name:'Broker status'})).toBeInTheDocument();
  } finally {useAppearance.getState().replace(DEFAULT_APPEARANCE);}
});
