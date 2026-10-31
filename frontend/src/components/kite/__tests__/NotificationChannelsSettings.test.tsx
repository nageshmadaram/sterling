import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

const mocks = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn(), del: vi.fn(), open: vi.fn() }));
vi.mock('../../../utils/api', () => ({ api: { get: mocks.get, post: mocks.post, put: mocks.put, delete: mocks.del } }));
vi.mock('../config/registry', () => ({ openSettingsSection: mocks.open }));

import { NotificationChannelsSettings, type ChannelStatus } from '../NotificationChannelsSettings';

function channel(overrides: Partial<ChannelStatus>): ChannelStatus {
  return {
    id: 'telegram', kind: 'telegram', label: 'Telegram', source: 'builtin', enabled: true, min_severity: 'INFO',
    categories: [], available: false, status: 'No Telegram destination is configured', masked_url: '',
    removable: false, critical_capable: false, last_success_ms: 0, last_failure_ms: 0, last_error: '',
    ...overrides,
  };
}

const response = (administrator = true) => ({
  administrator, apprise_installed: true, escalate_after_s: 300, critical_ready: false,
  channels: [
    channel({ id: 'in_app', kind: 'in_app', label: 'In-app notification centre', available: true, status: 'Shown in the bell menu' }),
    channel({}),
    channel({ id: 'apprise:abc', kind: 'apprise', label: 'Ops ntfy', source: 'settings', masked_url: 'ntfy://•••opic', removable: true, available: true, status: 'Ready', critical_capable: true }),
    channel({ id: 'env:1:aa', kind: 'apprise', label: 'discord://•••oken (environment)', source: 'env', available: true, status: 'Ready' }),
  ],
});

function mount() {
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><NotificationChannelsSettings /></QueryClientProvider>);
}

beforeEach(() => { vi.resetAllMocks(); mocks.get.mockResolvedValue(response()); });
afterEach(() => cleanup());

it('lists every channel with readiness and warns when nothing can reach the operator', async () => {
  mount();
  expect(await screen.findByText(/No channel has proved it can reach you/)).toBeInTheDocument();
  expect(screen.getByText(/escalate after 5 min/)).toBeInTheDocument();
  const telegram = screen.getByRole('listitem', { name: 'Telegram channel' });
  expect(telegram).toHaveTextContent('Not ready · No Telegram destination is configured');
  expect(screen.getByText('ntfy://•••opic')).toBeInTheDocument();
  const env = screen.getByRole('listitem', { name: /environment\) channel/ });
  expect(within(env).getByRole('checkbox')).toBeDisabled();
  expect(within(env).queryByRole('button', { name: 'Remove' })).toBeNull();
});

it('sends a test per channel and reports the result', async () => {
  mocks.post.mockResolvedValue({ delivered: false, detail: 'No Telegram destination is configured' });
  mount();
  const telegram = await screen.findByRole('listitem', { name: 'Telegram channel' });
  fireEvent.click(within(telegram).getByRole('button', { name: 'Send test notification' }));
  await waitFor(() => expect(mocks.post).toHaveBeenCalledWith('/api/v1/auth/notifications/channels/telegram/test', {}));
  expect(await within(telegram).findByText('Not delivered: No Telegram destination is configured')).toBeInTheDocument();
});

it('changes the minimum severity and removes a URL channel', async () => {
  mocks.put.mockResolvedValue({});
  mocks.del.mockResolvedValue({ removed: true });
  mount();
  const ntfy = await screen.findByRole('listitem', { name: 'Ops ntfy channel' });
  fireEvent.change(within(ntfy).getByRole('combobox'), { target: { value: 'CRITICAL' } });
  await waitFor(() => expect(mocks.put).toHaveBeenCalledWith(
    '/api/v1/auth/notifications/channels/apprise%3Aabc', { enabled: true, min_severity: 'CRITICAL', categories: [] }));
  fireEvent.click(within(ntfy).getByRole('button', { name: 'Remove' }));
  await waitFor(() => expect(mocks.del).toHaveBeenCalledWith('/api/v1/auth/notifications/channels/apprise%3Aabc'));
});

it('adds an Apprise URL through a masked input', async () => {
  mocks.post.mockResolvedValue({});
  mount();
  const input = await screen.findByLabelText('Notification URL');
  expect(input).toHaveAttribute('type', 'password');
  fireEvent.change(input, { target: { value: 'ntfy://ntfy.sh/my-secret-topic' } });
  fireEvent.change(screen.getByLabelText('Name (optional)'), { target: { value: 'Phone' } });
  fireEvent.click(screen.getByRole('button', { name: 'Add channel' }));
  await waitFor(() => expect(mocks.post).toHaveBeenCalledWith('/api/v1/auth/notifications/channels',
    { url: 'ntfy://ntfy.sh/my-secret-topic', label: 'Phone', min_severity: 'WARNING', categories: [] }));
  expect(await screen.findByText(/Channel added/)).toBeInTheDocument();
});

it('hides URL entry from a non-administrator', async () => {
  mocks.get.mockResolvedValue(response(false));
  mount();
  expect(await screen.findByText(/Only the administrator can add URL channels/)).toBeInTheDocument();
  expect(screen.queryByLabelText('Notification URL')).toBeNull();
});
