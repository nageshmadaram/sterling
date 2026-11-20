import {afterEach, beforeEach, expect, it, vi} from 'vitest';
import {cleanup, fireEvent, render, screen, waitFor} from '@testing-library/react';
import {QueryClient, QueryClientProvider} from '@tanstack/react-query';
import {LoginGate} from '../LoginGate';
import {beginSterlingEnrollment, confirmSterlingEnrollment, loginSterling, verifySterlingTotp} from '../../../utils/auth';

vi.mock('qrcode', () => ({toDataURL: vi.fn().mockResolvedValue('data:image/png;base64,synthetic-image')}));
vi.mock('../../../utils/api', () => ({api: {get: vi.fn()}}));
vi.mock('../../../utils/auth', () => ({
  clearAuthTokens: vi.fn(), clearBrowserNavigationSession: vi.fn(async()=>{}), loginSterling: vi.fn(),
  telegramInitData: () => '', loginWithTelegram: vi.fn(),
  beginSterlingEnrollment: vi.fn(), confirmSterlingEnrollment: vi.fn(),
  verifySterlingTotp: vi.fn(),
}));

const ua = Object.getOwnPropertyDescriptor(navigator, 'userAgent');
let resolveVerify: (() => void) | undefined;

beforeEach(() => {
  vi.clearAllMocks();
  resolveVerify = undefined;
  window.history.replaceState({}, '', '/?sterling_login=1');
  vi.mocked(loginSterling).mockResolvedValue({
    challenge_token: 'synthetic-verified-password', requires_totp: true, setup_required: false,
  });
  vi.mocked(verifySterlingTotp).mockImplementation(() => new Promise(resolve => {
    resolveVerify = resolve;
  }));
});

afterEach(() => {
  cleanup();
  if (ua) Object.defineProperty(navigator, 'userAgent', ua);
  Object.defineProperty(navigator, 'clipboard', {configurable: true, value: undefined});
  window.history.replaceState({}, '', '/');
});

async function login() {
  render(<QueryClientProvider client={new QueryClient()}>
    <LoginGate><div data-testid="workspace">Workspace</div></LoginGate>
  </QueryClientProvider>);
  fireEvent.change(screen.getByLabelText('Username'), {target: {value: 'synthetic-user'}});
  fireEvent.change(screen.getByLabelText('Password'), {target: {value: 'synthetic-password'}});
  fireEvent.click(screen.getByRole('button', {name: 'Sign in'}));
  return screen.findByRole('form', {name: 'SterlingHQ authenticator verification'});
}

it('auto-verifies after six digits, not five; a manual button tap cannot duplicate a pending request', async () => {
  await login();
  const field = screen.getByLabelText('6-digit authenticator code');
  fireEvent.change(field, {target: {value: '12345'}});
  await new Promise(resolve => setTimeout(resolve, 350));
  expect(verifySterlingTotp).not.toHaveBeenCalled();
  fireEvent.change(field, {target: {value: '123456'}});
  await waitFor(() => expect(verifySterlingTotp).toHaveBeenCalledTimes(1));
  expect(vi.mocked(verifySterlingTotp).mock.calls[0].slice(0,2)).toEqual([
    'synthetic-verified-password', '123456',
  ]);
  expect(screen.getByRole('button', {name: 'Verifying…'})).toBeDisabled();
  fireEvent.submit(screen.getByRole('form', {name: 'SterlingHQ authenticator verification'}));
  expect(verifySterlingTotp).toHaveBeenCalledTimes(1);
  expect(resolveVerify).toBeTypeOf('function');
});

it('rejected OTP is never retried in an effect loop until the user changes it', async () => {
  vi.mocked(verifySterlingTotp).mockRejectedValue(new Error('Incorrect code'));
  await login();
  const field = screen.getByLabelText('6-digit authenticator code');
  fireEvent.change(field, {target: {value: '123456'}});
  expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect code');
  await new Promise(resolve => setTimeout(resolve, 500));
  expect(verifySterlingTotp).toHaveBeenCalledTimes(1);
  fireEvent.change(field, {target: {value: '12345'}});
  fireEvent.change(field, {target: {value: '123457'}});
  await waitFor(() => expect(verifySterlingTotp).toHaveBeenCalledTimes(2));
});

it('a recovery code is submitted only on explicit action', async () => {
  await login();
  fireEvent.click(screen.getByRole('button', {name: 'Recovery code'}));
  fireEvent.change(screen.getByLabelText('24-character recovery code'), {
    target: {value: 'abcdef0123456789abcdef01'},
  });
  await new Promise(resolve => setTimeout(resolve, 400));
  expect(verifySterlingTotp).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', {name: 'Verify and sign in'}));
  expect(verifySterlingTotp).toHaveBeenCalledTimes(1);
});

it('pasting valid six digits starts verification automatically after explicit clipboard permission', async () => {
  const readText = vi.fn().mockResolvedValue(' 12 34 56 ');
  Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {readText}});
  await login();
  expect(readText).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', {name: 'Paste verification code'}));
  await waitFor(() => expect(verifySterlingTotp).toHaveBeenCalledTimes(1));
  expect(readText).toHaveBeenCalledTimes(1);
});

it('enrollment auto-verifies but still displays recovery codes, not an immediate dashboard', async () => {
  vi.mocked(loginSterling).mockResolvedValue({
    challenge_token: 'synthetic-setup', requires_totp: true, setup_required: true,
  });
  vi.mocked(beginSterlingEnrollment).mockResolvedValue({
    secret: 'JBSWY3DPEHPK3PXP',
    otpauth_uri: 'otpauth://totp/Sterling:test?secret=JBSWY3DPEHPK3PXP&issuer=Sterling',
    issuer: 'Sterling', account: 'test',
  });
  vi.mocked(confirmSterlingEnrollment).mockResolvedValue({
    recovery_codes: ['synthetic-recovery-only'],
    session: {access_token: 'synthetic-token', refresh_token: 'synthetic-refresh', token_type: 'bearer'},
  });
  await login();
  await screen.findByRole('button', {name: 'Open authenticator app'});
  fireEvent.change(screen.getByLabelText('6-digit authenticator code'), {target: {value: '123456'}});
  await waitFor(() => expect(confirmSterlingEnrollment).toHaveBeenCalledTimes(1));
  expect(await screen.findByRole('region', {name: 'Recovery codes'})).toBeInTheDocument();
  expect(screen.queryByTestId('workspace')).not.toBeInTheDocument();
});

it('Start over cancels an auto-submitted code, retaining password login', async () => {
  await login();
  fireEvent.change(screen.getByLabelText('6-digit authenticator code'), {target: {value: '123456'}});
  await waitFor(() => expect(verifySterlingTotp).toHaveBeenCalledTimes(1));
  fireEvent.click(screen.getByRole('button', {name: 'Start over with username and password'}));
  expect(vi.mocked(verifySterlingTotp).mock.calls[0][2]?.aborted).toBe(true);
  resolveVerify?.();
  await waitFor(() => expect(screen.getByRole('form', {name: 'SterlingHQ login'})).toBeInTheDocument());
});

it('offers a mobile app opener but does not expose enrollment secret during existing-account verification', async () => {
  Object.defineProperty(navigator, 'userAgent', {configurable: true, value: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile'});
  await login();
  const link = screen.getByRole('button', {name: 'Open authenticator'});
  expect(link).toHaveAttribute('href', 'otpauth://');
  expect(link).toHaveClass('signin-open-app');
  expect(screen.queryByLabelText('Authenticator setup secret')).not.toBeInTheDocument();
});

it('offers an app-neutral Android launcher without a vendor package', async () => {
  Object.defineProperty(navigator, 'userAgent', {configurable: true, value: 'Mozilla/5.0 (Linux; Android 15; Pixel 8) Chrome/128'});
  await login();
  const link = screen.getByRole('button', {name: 'Open authenticator'});
  expect(link).toHaveAttribute('href', 'otpauth://');
});

it('disables Verify immediately while an automatic paste is queued, and allows retry after failure', async () => {
  let rejectRequest!: (error: Error) => void;
  vi.mocked(verifySterlingTotp).mockImplementation(() => new Promise((_,reject) => {rejectRequest=reject;}));
  Object.defineProperty(navigator,'clipboard',{configurable:true,value:{readText:async()=> '123456'}});
  await login();
  fireEvent.click(screen.getByRole('button',{name:'Paste verification code'}));
  const pending=await screen.findByRole('button',{name:'Verifying…'});
  expect(pending).toBeDisabled();
  expect(verifySterlingTotp).not.toHaveBeenCalled();
  await waitFor(()=>expect(verifySterlingTotp).toHaveBeenCalledTimes(1));
  expect(pending).toBeDisabled();
  rejectRequest(new Error('Synthetic rejection'));
  await screen.findByText('Synthetic rejection');
  expect(screen.getByRole('button',{name:'Verify and sign in'})).toBeEnabled();
});
