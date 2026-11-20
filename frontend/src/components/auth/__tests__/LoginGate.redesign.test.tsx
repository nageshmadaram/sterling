import {afterEach, beforeEach, expect, it, vi} from 'vitest';
import {cleanup, fireEvent, render, screen, waitFor} from '@testing-library/react';
import {QueryClient, QueryClientProvider} from '@tanstack/react-query';
import {LoginGate} from '../LoginGate';
import {savePendingMfa,readPendingMfa,PENDING_MFA_KEY} from '../../../utils/pendingMfa';
import {beginSterlingEnrollment, confirmSterlingEnrollment, loginSterling, verifySterlingTotp} from '../../../utils/auth';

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
  expect(screen.getByRole('form', {name: 'SterlingHQ login'})).toBeInTheDocument();
  expect(screen.getByLabelText('Username')).toHaveValue('');
  expect(screen.getByLabelText('Password')).toHaveValue('');
  expect(window.location.search).toContain('sterling_login=1');
  expect(loginSterling).toHaveBeenCalledTimes(1);
  resolveEnrollment(demo);
  await waitFor(() => expect(screen.queryByText('Preparing your authenticator setup…')).not.toBeInTheDocument());
  expect(screen.queryByRole('form', {name: 'SterlingHQ authenticator verification'})).not.toBeInTheDocument();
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
  fireEvent.submit(screen.getByRole('form', {name: 'SterlingHQ authenticator verification'}));
  expect(verifySterlingTotp).toHaveBeenCalledOnce();
  const signal = vi.mocked(verifySterlingTotp).mock.calls[0][2];
  expect(signal).toBeDefined();
  fireEvent.click(screen.getByRole('button', {name: 'Start over with username and password'}));
  expect(signal?.aborted).toBe(true);
  resolveVerification();
  await waitFor(() => expect(screen.getByRole('form', {name: 'SterlingHQ login'})).toBeInTheDocument());
  expect(screen.queryByRole('form', {name: 'SterlingHQ authenticator verification'})).not.toBeInTheDocument();
  expect(loginSterling).toHaveBeenCalledTimes(1);
});

it('resumes the existing MFA challenge after remount without another password login',async()=>{
 vi.mocked(loginSterling).mockResolvedValue({challenge_token:'synthetic-resume-ticket',requires_totp:true,setup_required:false});
 renderGate();submitPassword();await screen.findByRole('form',{name:'SterlingHQ authenticator verification'});
 const saved=readPendingMfa()!;expect(saved.challenge_token).toBe('synthetic-resume-ticket');
 cleanup();renderGate();await screen.findByRole('form',{name:'SterlingHQ authenticator verification'});
 expect(loginSterling).toHaveBeenCalledTimes(1);expect(screen.queryByRole('form',{name:'SterlingHQ login'})).not.toBeInTheDocument();
 expect(screen.getByLabelText('6-digit authenticator code')).toHaveValue('');expect(readPendingMfa()!.expires_at).toBe(saved.expires_at);
 fireEvent.click(screen.getByRole('button',{name:'Start over with username and password'}));expect(readPendingMfa()).toBeNull();
});
it('restores enrollment using the existing server secret, then clears continuation on success',async()=>{
 savePendingMfa({challenge_token:'synthetic-setup-resume',requires_totp:true,setup_required:true});
 vi.mocked(beginSterlingEnrollment).mockResolvedValue(demo);
 vi.mocked(confirmSterlingEnrollment).mockResolvedValue({recovery_codes:['synthetic-recovery'],session:{access_token:'synthetic',refresh_token:'synthetic'}});
 renderGate();await screen.findByRole('button',{name:'Open authenticator app'});
 expect(beginSterlingEnrollment).toHaveBeenCalledWith('synthetic-setup-resume');expect(loginSterling).not.toHaveBeenCalled();
 expect(sessionStorage.getItem(PENDING_MFA_KEY)).not.toContain(demo.secret);
 fireEvent.change(screen.getByLabelText('6-digit authenticator code'),{target:{value:'123456'}});
 fireEvent.submit(screen.getByRole('form',{name:'SterlingHQ authenticator verification'}));
 await screen.findByRole('heading',{name:'Save your recovery codes'});expect(readPendingMfa()).toBeNull();
});
it('does not resume an expired stored MFA challenge',()=>{
 sessionStorage.setItem(PENDING_MFA_KEY,JSON.stringify({requires_totp:true,setup_required:false,challenge_token:'expired',expires_at:1}));
 renderGate();expect(screen.getByRole('form',{name:'SterlingHQ login'})).toBeInTheDocument();expect(readPendingMfa()).toBeNull();
});

it('clears a server-rejected expired challenge and returns to password entry',async()=>{
 savePendingMfa({challenge_token:'synthetic-revoked',requires_totp:true,setup_required:false});
 vi.mocked(verifySterlingTotp).mockRejectedValue(new Error('Invalid or expired authentication challenge'));
 renderGate();await screen.findByRole('form',{name:'SterlingHQ authenticator verification'});
 fireEvent.change(screen.getByLabelText('6-digit authenticator code'),{target:{value:'123456'}});
 fireEvent.submit(screen.getByRole('form',{name:'SterlingHQ authenticator verification'}));
 await screen.findByRole('form',{name:'SterlingHQ login'});expect(readPendingMfa()).toBeNull();
});
