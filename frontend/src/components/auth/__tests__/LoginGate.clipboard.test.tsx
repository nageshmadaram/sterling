import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { LoginGate } from '../LoginGate';
import { loginSterling, verifySterlingTotp } from '../../../utils/auth';

vi.mock('../../../utils/api', () => ({ api: { get: vi.fn() } }));
vi.mock('../../../utils/auth', () => ({
  clearAuthTokens: vi.fn(), clearBrowserNavigationSession: vi.fn(async()=>{}), loginSterling: vi.fn(),
  telegramInitData: () => '', loginWithTelegram: vi.fn(),
  beginSterlingEnrollment: vi.fn(), confirmSterlingEnrollment: vi.fn(),
  verifySterlingTotp: vi.fn(),
}));

beforeEach(() => {
  vi.clearAllMocks();
  window.history.replaceState({}, '', '/?sterling_login=1');
  vi.mocked(loginSterling).mockResolvedValue({
    challenge_token: 'synthetic-ticket', requires_totp: true, setup_required: false,
  });
  vi.mocked(verifySterlingTotp).mockImplementation(() => new Promise<void>(() => {}));
});
afterEach(() => {
  cleanup();
  Object.defineProperty(navigator, 'clipboard', {configurable: true, value: undefined});
  window.history.replaceState({}, '', '/');
});

async function verificationScreen() {
  render(<QueryClientProvider client={new QueryClient()}>
    <LoginGate><div>Dashboard</div></LoginGate>
  </QueryClientProvider>);
  fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'test-user' } });
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'synthetic-password' } });
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));
  return screen.findByRole('button', { name: 'Paste verification code' });
}

function mockClipboard(readText: () => Promise<string>) {
  Object.defineProperty(navigator, 'clipboard', {
    configurable: true,
    value: { readText },
  });
}

it('pastes a six-digit authenticator code when tapped, then auto-verifies once', async () => {
  const readText = vi.fn().mockResolvedValue('12 34 56');
  mockClipboard(readText);
  await verificationScreen();
  expect(readText).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'Paste verification code' }));
  await waitFor(() => expect(screen.getByLabelText('6-digit authenticator code')).toHaveValue('123456'));
  expect(readText).toHaveBeenCalledTimes(1);
  await waitFor(() => expect(verifySterlingTotp).toHaveBeenCalledTimes(1));
});

it('accepts a single 24-character recovery code', async () => {
  mockClipboard(vi.fn().mockResolvedValue('ab cd ef 0123456789abcdef01'));
  await verificationScreen();
  fireEvent.click(screen.getByRole('button', { name: 'Recovery code' }));
  fireEvent.click(screen.getByRole('button', { name: 'Paste verification code' }));
  await waitFor(() => expect(screen.getByLabelText('24-character recovery code')).toHaveValue('abcdef0123456789abcdef01'));
  expect(verifySterlingTotp).not.toHaveBeenCalled();
});

it('does not fill the field with unrelated clipboard contents', async () => {
  mockClipboard(vi.fn().mockResolvedValue('some other clipboard text'));
  await verificationScreen();
  fireEvent.click(screen.getByRole('button', { name: 'Paste verification code' }));
  expect(await screen.findByRole('alert')).toHaveTextContent(/Clipboard must contain/);
  expect(screen.getByLabelText('6-digit authenticator code')).toHaveValue('');
});

it('keeps manual paste available when browser denies clipboard permission', async () => {
  mockClipboard(vi.fn().mockRejectedValue(new Error('Permission denied')));
  await verificationScreen();
  fireEvent.click(screen.getByRole('button', { name: 'Paste verification code' }));
  expect(await screen.findByRole('alert')).toHaveTextContent(/Long-press the code field/);
  expect(screen.getByLabelText('6-digit authenticator code')).toHaveFocus();
});
