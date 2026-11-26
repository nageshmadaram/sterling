import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AlertItem } from '../../../hooks/useAlertCentre';

const mocks = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  listener: null as null | ((frame: Record<string, unknown>) => void),
  toast: vi.fn(),
  openSection: vi.fn(),
}));
vi.mock('../../../utils/api', () => ({ api: { get: mocks.get, post: mocks.post } }));
vi.mock('../../../hooks/useKiteLiveTicks', () => ({
  subscribeNotificationFrames: (listener: (frame: Record<string, unknown>) => void) => {
    mocks.listener = listener;
    return () => { mocks.listener = null; };
  },
}));
vi.mock('../../../store/useKiteNotifications', () => ({ notifyOrder: mocks.toast }));
vi.mock('../config/registry', () => ({ openSettingsSection: mocks.openSection }));

import { CriticalAlertBanner, NotificationBell, NotificationCentre } from '../NotificationCentre';
import { resetBrowserNotificationsForTests } from '../../../hooks/useAlertCentre';

function alert(overrides: Partial<AlertItem> = {}): AlertItem {
  return {
    id: 'NTF-1', uid: 'default', severity: 'CRITICAL', category: 'control',
    title: 'Kill Switch Engaged - ALL STRATEGIES', what_happened: 'Operator pressed the kill switch',
    trading_blocked: true, affected: ['all strategies'], next_action: 'Check positions in the broker app',
    created_at_ms: Date.UTC(2026, 9, 30, 4, 0), acknowledged: false, escalations: 0, first_delivered_ms: 0,
    deliveries: [{ channel: 'telegram', state: 'pending', attempts: 2, last_error: 'No Telegram destination is configured', delivered_ms: 0 }],
    ...overrides,
  };
}

function mount(ui: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
  return client;
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.listener = null;
  resetBrowserNotificationsForTests();
  vi.stubGlobal('Notification', undefined);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('notification bell', () => {
  it('shows the unread count and lists the four runbook fields', async () => {
    mocks.get.mockResolvedValue({ items: [alert()], unacknowledged: 1, critical_unacknowledged: 1 });
    mount(<NotificationBell />);
    const bell = await screen.findByRole('button', { name: 'Notifications, 1 unread, 1 critical' });
    expect(screen.getByTestId('notification-unread')).toHaveTextContent('1');
    fireEvent.click(bell);
    const panel = screen.getByRole('dialog', { name: 'Notification centre' });
    const grip=screen.getByRole('slider',{name:'Notifications window height'});
    expect(grip).toHaveAttribute('aria-valuenow','100');
    fireEvent.keyDown(grip,{key:'End'});
    expect(grip).toHaveAttribute('aria-valuenow','100');
    expect(panel.style.getPropertyValue('--kite-sheet-height')).toBe('100dvh');
    expect(panel.querySelector('.kite-sheet-body')).toBeInTheDocument();
    expect(panel).toHaveTextContent('Operator pressed the kill switch');
    expect(panel).toHaveTextContent('New trading is blocked');
    expect(panel).toHaveTextContent('all strategies');
    expect(panel).toHaveTextContent('Check positions in the broker app');
    expect(panel).toHaveTextContent('Retrying: telegram (No Telegram destination is configured)');
  });

  it('acknowledges one alert and updates the count', async () => {
    mocks.get.mockResolvedValue({ items: [alert()], unacknowledged: 1, critical_unacknowledged: 1 });
    mocks.post.mockResolvedValue({ acknowledged: 1, unacknowledged: 0, critical_unacknowledged: 0 });
    mount(<NotificationBell />);
    fireEvent.click(await screen.findByRole('button', { name: /Notifications, 1 unread/ }));
    mocks.get.mockResolvedValue({ items: [alert({ acknowledged: true })], unacknowledged: 0, critical_unacknowledged: 0 });
    fireEvent.click(screen.getByRole('button', { name: 'Acknowledge' }));
    await waitFor(() => expect(mocks.post).toHaveBeenCalledWith('/api/v1/auth/notifications/ack', { ids: ['NTF-1'] }));
    expect(await screen.findByRole('button', { name: 'Notifications' })).toBeInTheDocument();
  });

  it('opens the same expandable sheet and closes without acknowledging alerts',async()=>{
    mocks.get.mockResolvedValue({ items: [alert()], unacknowledged: 1, critical_unacknowledged: 1 });
    mount(<NotificationBell/>);
    const bell=await screen.findByRole('button',{name:/Notifications, 1 unread/});
    fireEvent.click(bell);
    const dialog=screen.getByRole('dialog',{name:'Notification centre'});
    expect(dialog).toHaveClass('kite-sheet-panel');
    expect(screen.getByRole('button',{name:'Acknowledge all'})).toBeEnabled();
    fireEvent.click(screen.getByRole('button',{name:'Close notifications'}));
    expect(screen.queryByRole('dialog',{name:'Notification centre'})).toBeNull();
    expect(mocks.post).not.toHaveBeenCalled();
  });

  it('says so when empty', async () => {
    mocks.get.mockResolvedValue({ items: [], unacknowledged: 0, critical_unacknowledged: 0 });
    mount(<NotificationBell />);
    fireEvent.click(await screen.findByRole('button', { name: 'Notifications' }));
    expect(screen.getByText('No notifications yet.')).toBeInTheDocument();
  });
});

describe('critical banner', () => {
  it('persists for an unacknowledged CRITICAL and flags one nobody received', async () => {
    mocks.get.mockResolvedValue({ items: [alert({ escalations: 2 })], unacknowledged: 1, critical_unacknowledged: 1 });
    mocks.post.mockResolvedValue({ acknowledged: 1, unacknowledged: 0, critical_unacknowledged: 0 });
    mount(<CriticalAlertBanner />);
    const banner = await screen.findByTestId('critical-alert-banner');
    expect(banner).toHaveTextContent('Critical');
    expect(banner).toHaveTextContent('Kill Switch Engaged');
    expect(banner.parentElement).toBe(document.body);
    expect(banner).toHaveTextContent('Not delivered to any phone or chat channel yet');
    fireEvent.click(screen.getByRole('button', { name: 'Alert channels' }));
    expect(mocks.openSection).toHaveBeenCalledWith('alertChannels');
    mocks.get.mockResolvedValue({ items: [alert({ acknowledged: true })], unacknowledged: 0, critical_unacknowledged: 0 });
    fireEvent.click(screen.getByRole('button', { name: 'Acknowledge' }));
    await waitFor(() => expect(screen.queryByTestId('critical-alert-banner')).toBeNull());
  });

  it('is absent when only non-critical alerts are open', async () => {
    mocks.get.mockResolvedValue({ items: [alert({ severity: 'WARNING' })], unacknowledged: 1, critical_unacknowledged: 0 });
    mount(<CriticalAlertBanner />);
    await waitFor(() => expect(mocks.get).toHaveBeenCalled());
    expect(screen.queryByTestId('critical-alert-banner')).toBeNull();
  });
});

describe('live stream bridge', () => {
  it('merges a live alert, raises the banner, and shows a browser notification once', async () => {
    const shown = vi.fn();
    class FakeNotification {
      static permission = 'granted';
      constructor(title: string, options: NotificationOptions) { shown(title, options); }
    }
    vi.stubGlobal('Notification', FakeNotification);
    mocks.get.mockResolvedValue({ items: [], unacknowledged: 0, critical_unacknowledged: 0 });
    mount(<><NotificationCentre /><NotificationBell /></>);
    await waitFor(() => expect(mocks.listener).not.toBeNull());
    await screen.findByRole('button', { name: 'Notifications' });
    act(() => { mocks.listener!(alert({ id: 'NTF-live' }) as unknown as Record<string, unknown>); });
    expect(await screen.findByTestId('critical-alert-banner')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Notifications, 1 unread, 1 critical' })).toBeInTheDocument();
    act(() => { mocks.listener!(alert({ id: 'NTF-live' }) as unknown as Record<string, unknown>); });
    expect(shown).toHaveBeenCalledTimes(1);
    expect(shown.mock.calls[0][0]).toBe('CRITICAL · Kill Switch Engaged - ALL STRATEGIES');
    expect(shown.mock.calls[0][1]).toMatchObject({ requireInteraction: true, tag: 'NTF-live' });
  });

  it('falls back to an in-app toast when browser notifications are not allowed', async () => {
    mocks.get.mockResolvedValue({ items: [], unacknowledged: 0, critical_unacknowledged: 0 });
    mount(<NotificationCentre />);
    await waitFor(() => expect(mocks.listener).not.toBeNull());
    act(() => { mocks.listener!(alert({ id: 'NTF-w', severity: 'WARNING' }) as unknown as Record<string, unknown>); });
    expect(mocks.toast).toHaveBeenCalledWith(expect.objectContaining({ kind: 'info', title: expect.stringContaining('WARNING') }));
  });
});

describe('notification copy', () => {
  it('shows the title once instead of repeating it in "What"', async () => {
    const { withoutRepeatedTitle } = await import('../NotificationCentre');
    expect(withoutRepeatedTitle('Broker Login Required - Kite KITE-4DD',
      'Broker Login Required (Kite KITE-4DD): No valid Kite session; orders are unavailable'))
      .toBe('No valid Kite session; orders are unavailable');
    expect(withoutRepeatedTitle('Static Ip - ALL STRATEGIES', 'Static Ip: Sterling cannot confirm its outbound IP'))
      .toBe('Sterling cannot confirm its outbound IP');
    expect(withoutRepeatedTitle('Broker Connected - Kite login successful',
      'Broker Connected - all (Kite login successful): Your Kite broker login was successful'))
      .toBe('Your Kite broker login was successful');
    // Unrelated text and title-only text are left untouched.
    expect(withoutRepeatedTitle('Kill Switch Engaged', 'Operator pressed the kill switch')).toBe('Operator pressed the kill switch');
    expect(withoutRepeatedTitle('Broker Connected', 'Broker Connected')).toBe('Broker Connected');
  });
});

it('retains the bottom alert and offers retry when acknowledgement fails',async()=>{
 mocks.get.mockResolvedValue({items:[alert()],unacknowledged:1,critical_unacknowledged:1});
 let rejectRequest!: (error:Error)=>void;
 mocks.post.mockImplementation(()=>new Promise((_,reject)=>{rejectRequest=reject;}));
 mount(<CriticalAlertBanner/>);
 fireEvent.click(await screen.findByRole('button',{name:'Acknowledge'}));
 expect(await screen.findByRole('button',{name:'Acknowledging…'})).toBeDisabled();
 await waitFor(()=>expect(mocks.post).toHaveBeenCalledTimes(1));
 rejectRequest(new Error('Synthetic acknowledgement failure'));
 expect(await screen.findByText('Could not acknowledge. Please try again.')).toBeInTheDocument();
 expect(screen.getByTestId('critical-alert-banner')).toBeInTheDocument();
 expect(screen.getByRole('button',{name:'Acknowledge'})).toBeEnabled();
});
