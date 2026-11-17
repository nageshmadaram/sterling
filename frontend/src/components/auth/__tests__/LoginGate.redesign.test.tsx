import {afterEach, beforeEach, expect, it, vi} from 'vitest';
import {cleanup, fireEvent, render, screen, waitFor} from '@testing-library/react';
import {QueryClient, QueryClientProvider} from '@tanstack/react-query';
import {LoginGate} from '../LoginGate';
import {beginSterlingEnrollment, loginSterling, verifySterlingTotp} from '../../../utils/auth';

vi.mock('qrcode', () => ({toDataURL: vi.fn().mockResolvedValue('data:image/png;base64,synthetic-test-image')}));
vi.mock('../../../utils/api', () => ({api: {get: vi.fn()}}));
vi.mock('../../../utils/auth', () => ({
  clearAuthTokens: vi.fn(), clearBrowserNavigationSession: vi.fn(async()=>{}), loginSterling: vi.fn(),
  telegramInitData: () => '', loginWithTelegram: vi.fn(),
  beginSterlingEnrollment: vi.fn(), confirmSterlingEnrollment: vi.fn(),
  verifySterlingTotp: vi.fn(),
}));

const demo = {
  secret: 'JBSWY3DPEHPK3PXP',
  otpauth_uri: 'otpauth://totp/Sterling:test-user?secret=JBSWY3DPEHPK3PXP&issuer=Sterling',
  account: 'test-user', issuer: 'Sterling',
};

beforeEach(() => {
  vi.clearAllMocks();
  window.history.replaceState({}, '', '/?sterling_login=1');
  vi.mocked(loginSterling).mockResolvedValue({
    challenge_token: 'synthetic-setup-ticket', requires_totp: true, setup_required: true,
  });
});

afterEach(() => {
  cleanup();
  window.history.replaceState({}, '', '/');
});

function renderGate() {
  render(<QueryClientProvider client={new QueryClient()}>
    <LoginGate><div data-testid="workspace">Workspace</div></LoginGate>
  </QueryClientProvider>);
}

function submitPassword() {
  fireEvent.change(screen.getByLabelText('Username'), {target: {value: 'test-user'}});
  fireEvent.change(screen.getByLabelText('Password'), {target: {value: 'synthetic-password'}});
  fireEvent.click(screen.getByRole('button', {name: 'Sign in'}));
}

it('Start over returns to a blank password form and ignores delayed enrollment', async () => {
  let resolveEnrollment!: (value: typeof demo) => void;
  vi.mocked(beginSterlingEnrollment).mockImplementation(() => new Promise<typeof demo>(resolve => {
    resolveEnrollment = resolve;
  }));
  renderGate();
  submitPassword();
  expect(await screen.findByText('Preparing your authenticator setup…')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', {name: 'Start over with username and password'}));
  expect(screen.getByRole('form', {name: 'Sterling login'})).toBeInTheDocument();
  expect(screen.getByLabelText('Username')).toHaveValue('');
  expect(screen.getByLabelText('Password')).toHaveValue('');
  expect(window.location.search).toContain('sterling_login=1');
  expect(loginSterling).toHaveBeenCalledTimes(1);
  resolveEnrollment(demo);
  await waitFor(() => expect(screen.queryByText('Preparing your authenticator setup…')).not.toBeInTheDocument());
  expect(screen.queryByRole('form', {name: 'Sterling authenticator verification'})).not.toBeInTheDocument();
  expect(loginSterling).toHaveBeenCalledTimes(1);
});

it('uses a visually actionable app opener with the correct deep link and setup fallback', async () => {
  vi.mocked(beginSterlingEnrollment).mockResolvedValue(demo);
  renderGate();
  submitPassword();
  const link = await screen.findByRole('button', {name: 'Open authenticator app'});
  expect(link.tagName).toBe('A');
  expect(link).toHaveAttribute('href', demo.otpauth_uri);
  expect(link).toHaveClass('signin-open-app');
  expect(screen.getByRole('button', {name: 'Copy setup key'})).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', {name: 'Help signing in'}));
  expect(screen.getByText(/Scan the QR code or copy the setup key if your app does not open/)).toBeInTheDocument();
  expect(screen.getByAltText('Private authenticator setup QR code')).toBeInTheDocument();
});

it('Start over does not silently reuse the previous username and password', async () => {
  vi.mocked(beginSterlingEnrollment).mockResolvedValue(demo);
  renderGate();
  submitPassword();
  await screen.findByRole('button', {name: 'Open authenticator app'});
  fireEvent.click(screen.getByRole('button', {name: 'Start over with username and password'}));
  expect(screen.getByLabelText('Username')).toHaveValue('');
  expect(screen.getByLabelText('Password')).toHaveValue('');
  expect(loginSterling).toHaveBeenCalledTimes(1);
});


it('Start over cancels a pending authenticator verification and stays on password entry', async () => {
  let resolveVerification!: () => void;
  vi.mocked(loginSterling).mockResolvedValue({
    challenge_token: 'verification-only-ticket', requires_totp: true, setup_required: false,
  });
  vi.mocked(verifySterlingTotp).mockImplementation(() => new Promise<void>(resolve => {
    resolveVerification = resolve;
  }));
  renderGate();
  submitPassword();
  await screen.findByRole('button', {name: 'Verify and sign in'});
  fireEvent.change(screen.getByLabelText('6-digit authenticator code'), {target: {value: '123456'}});
  fireEvent.submit(screen.getByRole('form', {name: 'Sterling authenticator verification'}));
  expect(verifySterlingTotp).toHaveBeenCalledOnce();
  const signal = vi.mocked(verifySterlingTotp).mock.calls[0][2];
  expect(signal).toBeDefined();
  fireEvent.click(screen.getByRole('button', {name: 'Start over with username and password'}));
  expect(signal?.aborted).toBe(true);
  resolveVerification();
  await waitFor(() => expect(screen.getByRole('form', {name: 'Sterling login'})).toBeInTheDocument());
  expect(screen.queryByRole('form', {name: 'Sterling authenticator verification'})).not.toBeInTheDocument();
  expect(loginSterling).toHaveBeenCalledTimes(1);
});
