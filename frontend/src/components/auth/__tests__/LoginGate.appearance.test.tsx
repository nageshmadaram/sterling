import { render, screen, waitFor, cleanup } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { LoginGate } from '../LoginGate';
import { useAppearance, DEFAULT_APPEARANCE } from '../../../appearance/store';
import { useStore } from '../../../store/useStore';

/**
 * The saved theme used to be applied only by WorkspaceRouter, which mounts after this gate lets the
 * user in. So sign-in, authenticator and backup-code screens ignored the chosen theme.
 */
const get = vi.hoisted(() => vi.fn());
vi.mock('../../../utils/api', () => ({ api: { get } }));
vi.mock('../../../utils/auth', () => ({ clearAuthTokens: vi.fn(), clearBrowserNavigationSession: vi.fn(async()=>{}), loginSterling: vi.fn(), rememberSterlingSession: vi.fn(), telegramInitData: () => '', loginWithTelegram: vi.fn(), beginSterlingEnrollment: vi.fn(), confirmSterlingEnrollment: vi.fn(), verifySterlingTotp: vi.fn(), verifySterlingBackupCode: vi.fn() }));
vi.mock('../BrokerLoginEntry', () => ({ BrokerLoginEntry: () => <div>Authenticated broker entry</div> }));

const root = () => document.documentElement;
function mount() {
  return render(<QueryClientProvider client={new QueryClient()}><LoginGate><div>App</div></LoginGate></QueryClientProvider>);
}

beforeEach(() => {
  useAppearance.getState().replace({ ...DEFAULT_APPEARANCE, preset: 'meridian-dark', base: 'dark' });
  useStore.getState().setTheme('dark');
});
afterEach(() => {
  cleanup(); vi.resetAllMocks(); window.history.replaceState({}, '', '/');
  useAppearance.getState().replace(DEFAULT_APPEARANCE); useStore.getState().setTheme('light');
  delete root().dataset.appearance; delete root().dataset.workspace;
});

it('applies the saved theme on the sign-in screen, before any session exists', async () => {
  get.mockRejectedValue(Object.assign(new Error('Sign in'), { status: 401 }));
  mount();
  await waitFor(() => expect(screen.getByRole('form', { name: 'SterlingHQ login' })).toBeInTheDocument());
  expect(root().dataset.appearance).toBe('meridian-dark');
  expect(root().dataset.workspace).toBe('login');
  expect(root().dataset.meridianAccent).toBe('teal');
});

it('applies it on the explicit sign-in route too', () => {
  window.history.replaceState({}, '', '/?sterling_login=1');
  mount();
  expect(root().dataset.appearance).toBe('meridian-dark');
});

it('leaves the theme to WorkspaceRouter once the session is verified', async () => {
  get.mockResolvedValue({ user_id: 'owner' });
  mount();
  await screen.findByText('App');
  // The gate renders the app and stops applying anything of its own.
  root().dataset.workspace = 'kite';
  await new Promise(resolve => setTimeout(resolve, 20));
  expect(root().dataset.workspace).toBe('kite');
});

it('falls back to the default theme when the saved preset does not match the base', async () => {
  useAppearance.getState().replace({ ...DEFAULT_APPEARANCE, preset: 'meridian', base: 'light' });
  useStore.getState().setTheme('dark');
  get.mockRejectedValue(Object.assign(new Error('Sign in'), { status: 401 }));
  mount();
  await waitFor(() => expect(screen.getByRole('form', { name: 'SterlingHQ login' })).toBeInTheDocument());
  expect(root().dataset.appearance).toBe('default');
});
