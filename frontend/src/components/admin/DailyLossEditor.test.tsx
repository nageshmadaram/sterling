import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { AccessEditor } from './AccessEditor';
import { resetDraftGuard } from '../kite/config/unsavedDraftGuard';

const api = vi.hoisted(() => ({ get: vi.fn(), put: vi.fn(), post: vi.fn(), delete: vi.fn() }));
vi.mock('../../utils/api', () => ({ api }));

const BASE = '/api/v1/auth/users/trader';
const view = (over: Record<string, unknown> = {}) => ({
  user_id: 'trader',
  administrator_limit: { enabled: true, soft_warn_inr: -1000, hard_halt_inr: -1500, is_default: true, disabled_until_ms: null },
  own_limit: null,
  in_force: { enabled: true, soft_warn_inr: -1000, hard_halt_inr: -1500 },
  default: { soft_warn_inr: -1000, hard_halt_inr: -1500 },
  today: { pnl_inr: -200, level: 'clear', halted_today: false },
  ...over,
});
const member = (administrator = false) => ({
  user_id: 'trader', revision: 1, administrator, active: true,
  sections: { brokers: { visible: false, grants: [] }, telegram: { visible: false, grants: [] },
    integrations: { visible: false, grants: [] }, releases: { visible: false, grants: [] } },
});

function routes(daily: unknown, administrator = false) {
  api.get.mockImplementation((path: string) => {
    if (path.endsWith('/daily-loss')) return Promise.resolve(daily);
    if (path.endsWith('/configuration-access')) return Promise.resolve(member(administrator));
    if (path.endsWith('/features')) return Promise.resolve({ user_id: 'trader', revision: 1,
      features: { kite: true, radio: true, tv: true }, visibility: { kite: true, radio: true, tv: true } });
    if (path.endsWith('/kite-login-access')) return Promise.resolve({ user_id: 'trader', revision: 1, active: true, enabled: true, expires_at_ms: null });
    return Promise.reject(new Error('unexpected ' + path));
  });
}
function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><AccessEditor userId="trader" /></QueryClientProvider>);
}

beforeEach(() => { vi.resetAllMocks(); routes(view()); });
afterEach(() => { cleanup(); resetDraftGuard(); });

it('sets the most this user may lose in a day, with a recorded reason', async () => {
  api.put.mockResolvedValue(view({ administrator_limit: { enabled: true, soft_warn_inr: -20000, hard_halt_inr: -50000, is_default: false, disabled_until_ms: null } }));
  show();
  fireEvent.change(await screen.findByLabelText('Halt at, rupees'), { target: { value: '50000' } });
  fireEvent.change(screen.getByLabelText('Warn at, rupees'), { target: { value: '20000' } });
  const save = screen.getByRole('button', { name: 'Save limit' });
  expect(save).toBeDisabled();
  fireEvent.change(screen.getByLabelText('Reason for this change'), { target: { value: 'sized for capital' } });
  fireEvent.submit(save.closest('form')!);
  await waitFor(() => expect(api.put).toHaveBeenCalledWith(`${BASE}/daily-loss`,
    { soft_warn_inr: -20000, hard_halt_inr: -50000, reason: 'sized for capital' }));
});

it('offers Resume today only when the user is halted, and it needs a reason', async () => {
  routes(view({ today: { pnl_inr: -2000, level: 'halt', halted_today: true } }));
  api.post.mockResolvedValue(view());
  show();
  expect(await screen.findByTestId('admin-daily-loss-today')).toHaveTextContent('Halted for the rest of today');
  const resume = screen.getByRole('button', { name: 'Resume today' });
  expect(resume).toBeDisabled();
  fireEvent.change(screen.getByLabelText('Reason for this change'), { target: { value: 'reviewed with trader' } });
  fireEvent.click(resume);
  await waitFor(() => expect(api.post).toHaveBeenCalledWith(`${BASE}/daily-loss/resume-today`, { reason: 'reviewed with trader' }));
});

it('does not offer Resume today when nothing is halted', async () => {
  show();
  await screen.findByTestId('admin-daily-loss-today');
  expect(screen.queryByRole('button', { name: 'Resume today' })).toBeNull();
});

it('switches the limit off only until the end of the day', async () => {
  api.post.mockResolvedValue(view({ administrator_limit: { enabled: false, soft_warn_inr: -1000, hard_halt_inr: -1500,
    is_default: true, disabled_until_ms: Date.now() + 3_600_000, disabled_reason: 'exchange incident' } }));
  show();
  fireEvent.change(await screen.findByLabelText('Reason for this change'), { target: { value: 'exchange incident' } });
  fireEvent.click(screen.getByRole('button', { name: 'Switch off until end of day' }));
  await waitFor(() => expect(api.post).toHaveBeenCalledWith(`${BASE}/daily-loss/off-today`, { reason: 'exchange incident' }));
  expect(await screen.findByText(/Switched off until the end of today: exchange incident/)).toBeInTheDocument();
});

it('is not shown for the administrator, who has no trading account', async () => {
  routes(view(), true);
  show();
  await screen.findByText(/designated administrator retains configuration authority/);
  expect(screen.queryByRole('region', { name: 'Daily loss limit' })).toBeNull();
});
