import { fireEvent, render, screen, waitFor, cleanup } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { KiteAssistedLogin } from '../KiteAssistedLogin';
const state = vi.hoisted(() => ({ accounts: [{ id: 'one', label: 'Main', kite_user_id: 'AA001' }], preferred: { id: null as string | null, revision: 0 }, api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() } }));
vi.mock('../../../utils/api', () => ({ api: state.api }));
vi.mock('../../../hooks/useKite', () => ({ useKiteAccounts: () => ({ data: { accounts: state.accounts, preferred_login_id: state.preferred.id, preferred_login_revision: state.preferred.revision } }) }));
beforeEach(() => { vi.clearAllMocks(); state.accounts = [{ id: 'one', label: 'Main', kite_user_id: 'AA001' }]; state.preferred={id:null,revision:0}; });
afterEach(cleanup);
function show() { render(<QueryClientProvider client={new QueryClient()}><KiteAssistedLogin /></QueryClientProvider>); }

const rejected = {
  id: 'rejected-login', account_id: 'one', username: 'AA001',
  phase: 'failed', error_code: 'credentials_rejected', credential_status: 'rejected',
  message: 'Kite rejected the saved user ID or password. Update the saved Kite login details before trying again.',
};
async function openRecovery() {
  show();
  fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'one' } });
  fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
  const trigger = await screen.findByRole('button', { name: 'Update saved Kite login' });
  expect(screen.getByRole('region', { name: 'Assisted broker login' })).toContainElement(trigger);
  fireEvent.click(trigger);
  return screen.getByRole('form', { name: 'Update rejected Kite login' });
}

it('shows inline recovery when explicit rejection arrives from the asynchronous status poll', async () => {
  state.api.post.mockResolvedValueOnce({ ...rejected, phase: 'opening', error_code: '', message: 'Opening Kite' });
  state.api.get.mockResolvedValueOnce(rejected);
  show();
  fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'one' } });
  fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
  expect(screen.queryByRole('button', { name: 'Update saved Kite login' })).toBeNull();
  expect(await screen.findByRole('button', { name: 'Update saved Kite login' }, { timeout: 3000 })).toBeInTheDocument();
  expect(state.api.get).toHaveBeenCalledWith('/api/v1/kite/assisted-login/rejected-login');
});
it('prevents duplicate credential saves on rapid consecutive submissions', async () => {
  state.api.post.mockResolvedValueOnce(rejected);
  state.api.put.mockImplementationOnce(() => new Promise(() => {}));
  const form = await openRecovery();
  fireEvent.change(screen.getByLabelText('Recovery new Kite password'), { target: { value: 'synthetic-secret-123' } });
  fireEvent.change(screen.getByLabelText('Recovery confirm Kite password'), { target: { value: 'synthetic-secret-123' } });
  fireEvent.submit(form);
  fireEvent.submit(form);
  expect(state.api.put).toHaveBeenCalledTimes(1);
});
it('shows editable masked credentials inside the same window only after a rejected login', async () => {
  state.api.post.mockResolvedValueOnce(rejected);
  const form = await openRecovery();
  expect(form).toHaveClass('kite-rejected-credentials__form');
  expect(screen.getByLabelText('Recovery Kite user ID')).toHaveValue('AA001');
  expect(screen.getByLabelText('Recovery new Kite password')).toHaveAttribute('type', 'password');
  expect(screen.getByLabelText('Recovery confirm Kite password')).toHaveAttribute('type', 'password');
  expect(state.api.put).not.toHaveBeenCalled();
});
it('updates the encrypted vault and permits explicit retry, never automatic login', async () => {
  state.api.post.mockResolvedValueOnce(rejected);
  state.api.put.mockResolvedValueOnce({ username: 'AA001', password_saved: true });
  const form = await openRecovery();
  fireEvent.change(screen.getByLabelText('Recovery new Kite password'), { target: { value: 'synthetic-secret-123' } });
  fireEvent.change(screen.getByLabelText('Recovery confirm Kite password'), { target: { value: 'synthetic-secret-123' } });
  fireEvent.submit(form);
  await waitFor(() => expect(state.api.put).toHaveBeenCalledWith(
    '/api/v1/kite/accounts/one/login-credentials',
    { username: 'AA001', password: 'synthetic-secret-123' },
  ));
  expect(await screen.findByText('Kite login details saved. Select Log in to try again.')).toBeInTheDocument();
  expect(screen.queryByRole('form', { name: 'Update rejected Kite login' })).toBeNull();
  expect(screen.getByRole('button', { name: 'Login with saved credentials' })).toBeEnabled();
  expect(state.api.post).toHaveBeenCalledTimes(1);
  expect(screen.queryByText('synthetic-secret-123')).toBeNull();
});
it('rejects mismatched passwords, clears draft secrets, and allows inline Cancel', async () => {
  state.api.post.mockResolvedValueOnce(rejected);
  const form = await openRecovery();
  fireEvent.change(screen.getByLabelText('Recovery new Kite password'), { target: { value: 'first' } });
  fireEvent.change(screen.getByLabelText('Recovery confirm Kite password'), { target: { value: 'different' } });
  fireEvent.submit(form);
  expect(screen.getByText('Passwords do not match.')).toBeInTheDocument();
  expect(state.api.put).not.toHaveBeenCalled();
  expect(screen.getByLabelText('Recovery new Kite password')).toHaveValue('');
  fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
  expect(screen.queryByRole('form', { name: 'Update rejected Kite login' })).toBeNull();
});
it('does not show recovery for other failure codes or another broker account', async () => {
  state.accounts.push({ id: 'two', label: 'Second', kite_user_id: 'BB002' });
  state.api.post.mockResolvedValueOnce({ ...rejected, error_code: 'kite_unreachable', message: 'Kite unavailable' });
  show();
  fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'one' } });
  fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
  expect(await screen.findByText('Kite unavailable')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Update saved Kite login' })).toBeNull();
  state.api.post.mockResolvedValueOnce(rejected);
  fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
  expect(await screen.findByRole('button', { name: 'Update saved Kite login' })).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'two' } });
  expect(screen.queryByRole('button', { name: 'Update saved Kite login' })).toBeNull();
});
it('redacts raw backend failure details and clears the failed password', async () => {
  state.api.post.mockResolvedValueOnce(rejected);
  state.api.put.mockRejectedValueOnce(Object.assign(new Error('internal secret detail'), { status: 403 }));
  const form = await openRecovery();
  fireEvent.change(screen.getByLabelText('Recovery new Kite password'), { target: { value: 'synthetic-secret-123' } });
  fireEvent.change(screen.getByLabelText('Recovery confirm Kite password'), { target: { value: 'synthetic-secret-123' } });
  fireEvent.submit(form);
  expect(await screen.findByText('You do not have permission to update this broker account.')).toBeInTheDocument();
  expect(screen.getByLabelText('Recovery new Kite password')).toHaveValue('');
  expect(screen.getByLabelText('Recovery confirm Kite password')).toHaveValue('');
  expect(screen.queryByText('internal secret detail')).toBeNull();
});

it('asks for account selection even with one account and submits only its ID', async () => {
  state.api.post.mockResolvedValue({ id: 'attempt', account_id: 'one', username: 'AA001', phase: 'awaiting_totp', message: 'Enter TOTP' });
  show();
  expect(screen.getByRole('button', { name: 'Login with saved credentials' })).toBeDisabled();
  fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'one' } });
  fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
  await screen.findByLabelText('Kite TOTP');
  expect(state.api.post).toHaveBeenCalledWith('/api/v1/kite/assisted-login', { account_id: 'one' });
  fireEvent.change(screen.getByLabelText('Kite TOTP'), { target: { value: '123456' } });
  fireEvent.click(screen.getByRole('button', { name: 'Verify TOTP' }));
  await waitFor(() => expect(state.api.post).toHaveBeenCalledWith('/api/v1/kite/assisted-login/attempt/totp', { code: '123456' }));
  expect(screen.getByLabelText('Kite TOTP')).toHaveValue('');
});
it('uses the selected second broker when multiple accounts are saved', async () => {
  state.accounts.push({ id: 'two', label: 'Second', kite_user_id: 'BB002' });
  state.api.post.mockResolvedValue({ id: 'attempt', phase: 'failed', message: 'Test stop' });
  show();
  fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'two' } });
  fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
  await waitFor(() => expect(state.api.post).toHaveBeenCalledWith('/api/v1/kite/assisted-login', { account_id: 'two' }));
});
it('shows a masked live broker frame and removes it when login is cancelled', async () => {
  const attempt = { id: 'preview-attempt', account_id: 'one', username: 'AA001', phase: 'awaiting_totp', message: 'Enter TOTP' };
  state.api.post.mockResolvedValue(attempt);
  state.api.get.mockImplementation((path: string) => Promise.resolve(path.endsWith('/preview')
    ? { image: 'data:image/png;base64,AAAA', captured_at_ms: 1000 }
    : attempt));
  state.api.delete.mockResolvedValue(undefined);
  show();
  fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'one' } });
  fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
  await screen.findByRole('button', { name: 'Show live browser view' });
  expect(screen.queryByRole('img')).toBeNull();
  expect(state.api.get).not.toHaveBeenCalledWith(expect.stringContaining('/preview'));
  fireEvent.click(screen.getByRole('button', { name: 'Show live browser view' }));
  const image = await screen.findByRole('img', { name: 'Live Kite login page with credential fields hidden' });
  expect(image).toHaveAttribute('src', 'data:image/png;base64,AAAA');
  expect(screen.getByText('Waiting for your TOTP…').closest('li')).toHaveAttribute('aria-current', 'step');
  expect(screen.getByText(/Password and OTP fields hidden/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Hide live browser view' }));
  await waitFor(() => expect(screen.queryByRole('img')).toBeNull());
  fireEvent.click(screen.getByRole('button', { name: 'Cancel broker login' }));
  await waitFor(() => expect(screen.queryByRole('img')).toBeNull());
});
it('tests saved credentials without asking for TOTP or claiming broker connection', async () => {
  state.api.post.mockResolvedValue({ id: 'test', account_id: 'one', username: 'AA001', phase: 'tested', credential_status: 'accepted', test_only: true, message: 'Kite accepted the saved user ID and password. TOTP is still required. No broker session was created.' });
  show();
  fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'one' } });
  fireEvent.click(screen.getByRole('button', { name: 'Test saved credentials' }));
  await waitFor(() => expect(state.api.post).toHaveBeenCalledWith('/api/v1/kite/assisted-login', { account_id: 'one', test_only: true }));
  expect(await screen.findByRole('status')).toHaveTextContent('Kite accepted the saved user ID and password');
  expect(screen.queryByLabelText('Kite TOTP')).toBeNull();
  expect(screen.getByRole('status')).toHaveTextContent('No broker session was created');
});
it('labels the current Kite Mobile App Code challenge instead of asking for the wrong authenticator', async () => {
  state.api.post.mockResolvedValue({ id: 'mobile-code', account_id: 'one', username: 'AA001', phase: 'awaiting_totp', credential_status: 'accepted', verification_method: 'Kite Mobile App Code', message: 'Enter the Mobile App Code shown in your Kite mobile app.' });
  show();
  fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'one' } });
  fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
  expect(await screen.findByLabelText('Kite Mobile App Code')).toBeInTheDocument();
  expect(screen.queryByLabelText('Kite TOTP')).toBeNull();
  expect(screen.getByRole('button', { name: 'Verify App Code' })).toBeDisabled();
  expect(screen.getByText('Waiting for your Mobile App Code…').closest('li')).toHaveAttribute('aria-current', 'step');
  expect(screen.queryByText('Waiting for your TOTP…')).toBeNull();
});

it('shows both app shortcuts for mobile external TOTP without replacing code entry', async () => {
  const oldUA = Object.getOwnPropertyDescriptor(navigator, 'userAgent');
  Object.defineProperty(navigator, 'userAgent', { configurable: true, value: 'Mozilla/5.0 (Linux; Android 16; Mobile)' });
  try {
    state.api.post.mockResolvedValue({ id: 'app-links', account_id: 'one', username: 'AA001',
      phase: 'awaiting_totp', verification_method: 'TOTP', message: 'Enter code' });
    show();
    fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'one' } });
    fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
    expect(await screen.findByRole('link', { name: 'Open Google Authenticator' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open Kite' })).toBeInTheDocument();
    expect(screen.getByLabelText('Kite TOTP')).toBeInTheDocument();
  } finally {
    cleanup();
    if (oldUA) Object.defineProperty(navigator, 'userAgent', oldUA);
  }
});

it('keeps app actions directly above Verify App Code in the same unbordered verification form', async () => {
  const oldUA = Object.getOwnPropertyDescriptor(navigator, 'userAgent');
  Object.defineProperty(navigator, 'userAgent', { configurable: true, value: 'Mozilla/5.0 (Linux; Android 16; Mobile)' });
  try {
    state.api.post.mockResolvedValue({
      id: 'layout', account_id: 'one', username: 'AA001', phase: 'awaiting_totp',
      verification_method: 'Kite Mobile App Code', message: 'Enter code',
    });
    show();
    fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'one' } });
    fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
    const form = await screen.findByRole('form', { name: 'Enter Kite verification code' });
    const actions = screen.getByRole('group', { name: 'Verification app shortcuts' });
    const verify = screen.getByRole('button', { name: 'Verify App Code' });
    expect(form).toHaveClass('kite-verification-form');
    expect(form).toContainElement(actions);
    expect(form).toContainElement(verify);
    expect(actions.nextElementSibling).toBe(verify);
    expect(screen.getByRole('link', { name: 'Open Kite' })).toHaveClass('kite-verification-app-button');
    expect(screen.getByRole('link', { name: 'Open Google Authenticator' })).toHaveClass('kite-verification-app-button');
    expect(screen.getByText('Activity').closest('details')).not.toHaveAttribute('open');
  } finally {
    cleanup();
    if (oldUA) Object.defineProperty(navigator, 'userAgent', oldUA);
  }
});

it('shows Resume and Cancel actions when another tab owns the broker login', async () => {
  state.api.post.mockRejectedValueOnce(Object.assign(
    new Error('A broker login is already running. Finish or cancel it first.'), { status: 409 },
  ));
  state.api.get.mockResolvedValueOnce({ attempt: {
    id: 'owner-attempt', account_id: 'one', username: 'AA001',
    phase: 'awaiting_totp', verification_method: 'Kite Mobile App Code', message: 'Enter code',
  } }).mockResolvedValueOnce({ id: 'owner-attempt', phase: 'cancelled', message: 'Cancelled' });
  state.api.delete.mockResolvedValueOnce(undefined);
  show();
  fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'one' } });
  fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
  const cancel = await screen.findByRole('button', { name: 'Cancel existing login' });
  expect(screen.getByRole('button', { name: 'Resume existing login' })).toBeEnabled();
  expect(screen.getByRole('group', { name: 'Existing Kite login' })).toBeInTheDocument();
  expect(state.api.get).toHaveBeenCalledWith('/api/v1/kite/assisted-login/active');
  fireEvent.click(cancel);
  await waitFor(() => expect(state.api.delete).toHaveBeenCalledWith('/api/v1/kite/assisted-login/owner-attempt'));
  expect(await screen.findByText('Previous login cancelled. You can start a fresh login.')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Cancel existing login' })).toBeNull();
  expect(screen.getByRole('button', { name: 'Login with saved credentials' })).toBeEnabled();
});

it('does not falsely claim cancellation when the login finishes during DELETE', async () => {
  state.api.post.mockRejectedValueOnce(Object.assign(
    new Error('A broker login is already running. Finish or cancel it first.'), { status: 409 },
  ));
  state.api.get.mockResolvedValueOnce({ attempt: {
    id: 'race', account_id: 'one', username: 'AA001',
    phase: 'awaiting_totp', verification_method: 'TOTP', message: 'Enter code',
  } }).mockResolvedValueOnce({ id: 'race', phase: 'done', message: 'Broker session saved.' });
  state.api.delete.mockResolvedValueOnce(undefined);
  show();
  fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'one' } });
  fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Cancel existing login' }));
  expect(await screen.findByText('The login completed before cancellation. Check your Kite connection.')).toBeInTheDocument();
  expect(screen.queryByText('Previous login cancelled. You can start a fresh login.')).toBeNull();
});

it('recovers an existing code-entry attempt without starting a second login', async () => {
  state.api.post.mockRejectedValueOnce(Object.assign(
    new Error('A broker login is already running. Finish or cancel it first.'), { status: 409 },
  ));
  state.api.get.mockResolvedValueOnce({ attempt: {
    id: 'resumable', account_id: 'one', username: 'AA001',
    phase: 'awaiting_totp', verification_method: 'TOTP', message: 'Enter code',
  } });
  show();
  fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'one' } });
  fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Resume existing login' }));
  expect(screen.getByLabelText('Kite TOTP')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Cancel broker login' })).toBeEnabled();
  expect(state.api.post).toHaveBeenCalledTimes(1);
});

it('fails closed when an old backend cannot identify the existing login', async () => {
  state.api.post.mockRejectedValueOnce(Object.assign(
    new Error('A broker login is already running. Finish or cancel it first.'), { status: 409 },
  ));
  state.api.get.mockRejectedValueOnce(Object.assign(new Error('Login attempt not found'), { status: 404 }));
  show();
  fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'one' } });
  fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Return there to cancel');
  expect(screen.queryByRole('button', { name: 'Cancel existing login' })).toBeNull();
  expect(state.api.delete).not.toHaveBeenCalled();
});

it('auto-submits six digits exactly once and waits through an in-flight submission', async () => {
  const attempt = { id: 'auto', account_id: 'one', username: 'AA001', phase: 'awaiting_totp', message: 'Enter code' };
  state.api.post.mockResolvedValueOnce(attempt).mockImplementationOnce(() => new Promise(() => {}));
  show();
  fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'one' } });
  fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
  const input = await screen.findByLabelText('Kite TOTP');
  fireEvent.change(input, { target: { value: '12345' } });
  expect(state.api.post).toHaveBeenCalledTimes(1);
  fireEvent.change(input, { target: { value: '123456' } });
  fireEvent.submit(screen.getByRole('form', { name: 'Enter Kite verification code' }));
  expect(state.api.post).toHaveBeenCalledTimes(2);
  expect(state.api.post).toHaveBeenLastCalledWith('/api/v1/kite/assisted-login/auto/totp', { code: '123456' });
  expect(input).toBeDisabled();
  expect(input).toHaveValue('');
});
it('requests fresh preview frames while expanded and stops on collapse', async () => {
  const attempt = { id: 'frames', account_id: 'one', username: 'AA001', phase: 'awaiting_totp', message: 'Enter code' };
  let frames = 0;
  state.api.post.mockResolvedValue(attempt);
  state.api.get.mockImplementation((path: string) => Promise.resolve(path.endsWith('/preview')
    ? { image: 'data:image/png;base64,' + (++frames === 1 ? 'AAAA' : 'BBBB'), captured_at_ms: Date.now() } : attempt));
  show();
  fireEvent.change(screen.getByLabelText('Broker account'), { target: { value: 'one' } });
  fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Show live browser view' }));
  await waitFor(() => expect(screen.getByRole('img')).toHaveAttribute('src', 'data:image/png;base64,BBBB'), { timeout: 2500 });
  fireEvent.click(screen.getByRole('button', { name: 'Hide live browser view' }));
  expect(screen.queryByRole('img')).toBeNull();
});
it('starts a Telegram-requested owned account once after account data is available', async () => {
  state.api.post.mockResolvedValue({ id: 'from-link', account_id: 'one', phase: 'failed', message: 'Stopped' });
  render(<QueryClientProvider client={new QueryClient()}><KiteAssistedLogin accountId="one" autoStart /></QueryClientProvider>);
  await waitFor(() => expect(state.api.post).toHaveBeenCalledTimes(1));
  expect(state.api.post).toHaveBeenCalledWith('/api/v1/kite/assisted-login', { account_id: 'one' });
});
it('never auto-starts an account absent from the signed-in profile', () => {
  render(<QueryClientProvider client={new QueryClient()}><KiteAssistedLogin accountId="foreign-account" autoStart /></QueryClientProvider>);
  expect(state.api.post).not.toHaveBeenCalled();
});

it('Telegram starts saved-credential login after the user chooses their account', async () => {
  state.api.post.mockResolvedValue({id:'chosen',phase:'failed',message:'Stopped'});
  render(<QueryClientProvider client={new QueryClient()}><KiteAssistedLogin autoStart /></QueryClientProvider>);
  expect(state.api.post).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText('Broker account'), {target:{value:'one'}});
  await waitFor(()=>expect(state.api.post).toHaveBeenCalledWith('/api/v1/kite/assisted-login',{account_id:'one'}));
  expect(state.api.post).toHaveBeenCalledTimes(1);
});

it('uses a broker profile that arrives after the login panel mounts',async()=>{
  const client=new QueryClient();
  const view=render(<QueryClientProvider client={client}><KiteAssistedLogin /></QueryClientProvider>);
  expect(screen.getByRole('button',{name:'Login with saved credentials'})).toBeDisabled();
  view.rerender(<QueryClientProvider client={client}><KiteAssistedLogin accountId="one" /></QueryClientProvider>);
  await waitFor(()=>expect(screen.getByRole('button',{name:'Login with saved credentials'})).toBeEnabled());
  state.api.post.mockResolvedValue({id:'arrived',phase:'failed',message:'Stopped'});
  fireEvent.click(screen.getByRole('button',{name:'Login with saved credentials'}));
  await waitFor(()=>expect(state.api.post).toHaveBeenCalledWith('/api/v1/kite/assisted-login',{account_id:'one'}));
});

it('refreshes broker status after a saved session without falsely declaring connection', async () => {
  const started = {
    id: 'saved-attempt', account_id: 'one', username: 'AA001',
    phase: 'awaiting_totp', message: 'Enter code',
  };
  const finished = {
    ...started, phase: 'done',
    message: 'Kite login successful for AA001. Broker session saved.',
  };
  state.api.post.mockResolvedValue(started);
  state.api.get.mockResolvedValue(finished);
  const saved = vi.fn();
  const client = new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={client}>
    <KiteAssistedLogin onSaved={saved} />
  </QueryClientProvider>);
  fireEvent.change(screen.getByLabelText('Broker account'), {target: {value: 'one'}});
  fireEvent.click(screen.getByRole('button', {name: 'Login with saved credentials'}));
  await waitFor(() => expect(saved).toHaveBeenCalledWith('one'), {timeout: 3500});
  expect(saved).toHaveBeenCalledTimes(1);
  expect(screen.getByText(/Broker session saved/)).toBeInTheDocument();
  expect(screen.queryByRole('button', {name: 'Login with saved credentials'})).toBeNull();
});

it('refreshes status on an immediate done response from the six-digit verification request', async () => {
  const waiting = {id: 'direct-done', account_id: 'one', username: 'AA001',
    phase: 'awaiting_totp', message: 'Enter app code'};
  const saved = vi.fn();
  state.api.post.mockResolvedValueOnce(waiting).mockResolvedValueOnce({
    ...waiting, phase: 'done', message: 'Kite login successful. Broker session saved.',
  });
  const client = new QueryClient({defaultOptions:{queries:{retry:false}}});
  const invalidate = vi.spyOn(client, 'invalidateQueries');
  render(<QueryClientProvider client={client}>
    <KiteAssistedLogin onSaved={saved} />
  </QueryClientProvider>);
  fireEvent.change(screen.getByLabelText('Broker account'), {target:{value:'one'}});
  fireEvent.click(screen.getByRole('button', {name:'Login with saved credentials'}));
  const input = await screen.findByLabelText('Kite TOTP');
  fireEvent.change(input, {target:{value:'123456'}});
  await waitFor(() => expect(saved).toHaveBeenCalledWith('one'));
  expect(saved).toHaveBeenCalledTimes(1);
  expect(invalidate).toHaveBeenCalledWith({queryKey:['kite-status']});
  expect(invalidate).toHaveBeenCalledWith({queryKey:['kite-accounts']});
  expect(screen.getByText(/Broker session saved/)).toBeInTheDocument();
});

it('shows immediate three-step progress while Kite is opening, without falsely showing a TOTP field', async () => {
  state.api.post.mockResolvedValue({ id:'slow-broker',account_id:'one',username:'AA001',
    phase:'submitting_password',credential_status:'not_checked',message:'Submitting password' });
  show();
  fireEvent.change(screen.getByLabelText('Broker account'),{target:{value:'one'}});
  fireEvent.click(screen.getByRole('button',{name:'Login with saved credentials'}));
  const journey=await screen.findByRole('navigation',{name:'Kite login journey'});
  expect(journey).toHaveTextContent('Open Kite');
  expect(journey).toHaveTextContent('Verify identity');
  expect(journey).toHaveTextContent('Connected');
  expect(screen.getByLabelText('Kite verification progress')).toHaveTextContent('Opening the broker verification page');
  expect(screen.queryByRole('form',{name:'Enter Kite verification code'})).toBeNull();
  expect(screen.queryByText('Connected to Kite')).toBeNull();
});

it('shows a recovery action when the Kite TOTP challenge cannot be located', async () => {
  const manual=vi.fn();
  state.api.post.mockResolvedValue({id:'missing-code',account_id:'one',username:'AA001',
    phase:'failed',error_code:'totp_form_changed',credential_status:'accepted',
    message:'Kite accepted the password but the TOTP form changed'});
  render(<QueryClientProvider client={new QueryClient()}>
    <KiteAssistedLogin onManualLogin={manual} />
  </QueryClientProvider>);
  fireEvent.change(screen.getByLabelText('Broker account'),{target:{value:'one'}});
  fireEvent.click(screen.getByRole('button',{name:'Login with saved credentials'}));
  const recovery=await screen.findByRole('region',{name:'Kite verification recovery'});
  expect(recovery).toHaveTextContent('Your saved password is not proven incorrect');
  expect(screen.queryByLabelText('Kite TOTP')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Continue on Kite'}));
  expect(manual).toHaveBeenCalledOnce();
  expect(state.api.post).toHaveBeenCalledTimes(1);
});

it('keeps a safe manual login action visible while verification is awaiting a broker code', async () => {
  const manual=vi.fn();
  state.api.post.mockResolvedValue({id:'needs-code',account_id:'one',username:'AA001',
    phase:'awaiting_totp',credential_status:'accepted',verification_method:'TOTP',
    message:'Enter TOTP'});
  render(<QueryClientProvider client={new QueryClient()}>
    <KiteAssistedLogin onManualLogin={manual} />
  </QueryClientProvider>);
  fireEvent.change(screen.getByLabelText('Broker account'),{target:{value:'one'}});
  fireEvent.click(screen.getByRole('button',{name:'Login with saved credentials'}));
  const field=await screen.findByLabelText('Kite TOTP');
  expect(field).toBeInTheDocument();
  expect(screen.getByRole('navigation',{name:'Kite login journey'})).toHaveTextContent('Verify identity');
  state.api.delete.mockResolvedValueOnce(undefined);
  state.api.get.mockResolvedValueOnce({id:'needs-code',account_id:'one',username:'AA001',
    phase:'cancelled',message:'Cancelled by user'});
  fireEvent.click(screen.getByRole('button',{name:/Trouble getting a code/}));
  await waitFor(()=>expect(state.api.delete).toHaveBeenCalledWith('/api/v1/kite/assisted-login/needs-code'));
  await waitFor(()=>expect(manual).toHaveBeenCalledOnce());
  expect(state.api.get).toHaveBeenCalledWith('/api/v1/kite/assisted-login/needs-code');
  expect(state.api.post).toHaveBeenCalledTimes(1);
});


it('selects the administrator-provided preferred sign-in when no other account is chosen', async()=>{
  state.accounts.push({id:'two',label:'Other profile',kite_user_id:'BB002'});
  state.preferred={id:'two',revision:4};
  state.api.post.mockResolvedValue({id:'pref-login',account_id:'two',username:'BB002',phase:'opening',message:'Opening Kite'});
  show();
  await waitFor(()=>expect(screen.getByRole('combobox',{name:'Broker account'})).toHaveValue('two'));
  expect(screen.getByText('Preferred sign-in')).toBeVisible();
  fireEvent.click(screen.getByRole('button',{name:'Login with saved credentials'}));
  await waitFor(()=>expect(state.api.post).toHaveBeenCalledWith('/api/v1/kite/assisted-login',{account_id:'two'}));
});

it('permits a Sterling user to prefer their own login without changing trading identity',async()=>{
  state.accounts.push({id:'two',label:'My second profile',kite_user_id:'BB002'});
  state.preferred={id:'one',revision:3};
  state.api.put.mockResolvedValue({account_id:'two',revision:4});
  show();
  fireEvent.change(screen.getByRole('combobox',{name:'Broker account'}),{target:{value:'two'}});
  fireEvent.click(screen.getByRole('button',{name:'Make preferred'}));
  await waitFor(()=>expect(state.api.put).toHaveBeenCalledWith('/api/v1/kite/login-preference',{
    account_id:'two',expected_revision:3,
  }));
  expect(await screen.findByText(/active trading account was not changed/)).toBeVisible();
  expect(state.api.post).not.toHaveBeenCalled();
});

it('reports a denied preference grant without implying any account or trading change',async()=>{
  state.api.put.mockRejectedValue(Object.assign(new Error('Administrator permission required'),{status:403}));
  show();
  fireEvent.change(screen.getByRole('combobox',{name:'Broker account'}),{target:{value:'one'}});
  fireEvent.click(screen.getByRole('button',{name:'Make preferred'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('Administrator permission required');
  expect(screen.queryByText(/Preferred sign-in updated/)).toBeNull();
  expect(state.api.post).not.toHaveBeenCalled();
});


it('shows the administrator permission blocker instead of starting an unauthorized login',async()=>{
  render(<QueryClientProvider client={new QueryClient()}>
    <KiteAssistedLogin accountId="one" loginAllowed={false} />
  </QueryClientProvider>);
  expect(await screen.findByRole('status')).toHaveTextContent('administrator approval');
  expect(screen.getByRole('button',{name:'Login with saved credentials'})).toBeDisabled();
  expect(screen.getByRole('button',{name:'Test saved credentials'})).toBeDisabled();
  expect(state.api.post).not.toHaveBeenCalled();
});

it('does not auto-start until login permission has been confirmed',async()=>{
  const {rerender}=render(<QueryClientProvider client={new QueryClient()}>
    <KiteAssistedLogin accountId="one" autoStart loginAccessLoading />
  </QueryClientProvider>);
  expect(state.api.post).not.toHaveBeenCalled();
  state.api.post.mockResolvedValue({id:'one-attempt',account_id:'one',username:'AA001',phase:'opening',message:'Opening Kite'});
  rerender(<QueryClientProvider client={new QueryClient()}>
    <KiteAssistedLogin accountId="one" autoStart loginAccessLoading={false} loginAllowed />
  </QueryClientProvider>);
  await waitFor(()=>expect(state.api.post).toHaveBeenCalledWith('/api/v1/kite/assisted-login',{account_id:'one'}));
});

it('confirms the active login really cancelled before reporting success', async () => {
  state.api.post.mockResolvedValueOnce({ id:'cancel-confirmed',account_id:'one',username:'AA001',
    phase:'awaiting_totp',message:'Enter code' });
  state.api.delete.mockResolvedValueOnce(undefined);
  state.api.get.mockResolvedValueOnce({id:'cancel-confirmed',account_id:'one',username:'AA001',
    phase:'cancelled',message:'Cancelled by user'});
  show();
  fireEvent.change(screen.getByLabelText('Broker account'), {target:{value:'one'}});
  fireEvent.click(screen.getByRole('button',{name:'Login with saved credentials'}));
  fireEvent.click(await screen.findByRole('button',{name:'Cancel broker login'}));
  await waitFor(()=>expect(state.api.get).toHaveBeenCalledWith('/api/v1/kite/assisted-login/cancel-confirmed'));
  expect(await screen.findByText(/Broker login cancelled. No new login session/)).toBeVisible();
  expect(screen.queryByRole('button',{name:'Cancel broker login'})).toBeNull();
});

it('does not report cancellation if the active Kite login completed first', async () => {
  state.api.post.mockResolvedValueOnce({ id:'cancel-raced',account_id:'one',username:'AA001',
    phase:'awaiting_totp',message:'Enter code'});
  state.api.delete.mockResolvedValueOnce(undefined);
  state.api.get.mockResolvedValueOnce({id:'cancel-raced',account_id:'one',username:'AA001',
    phase:'done',message:'Broker session saved'});
  show();
  fireEvent.change(screen.getByLabelText('Broker account'), {target:{value:'one'}});
  fireEvent.click(screen.getByRole('button',{name:'Login with saved credentials'}));
  fireEvent.click(await screen.findByRole('button',{name:'Cancel broker login'}));
  expect(await screen.findByText(/Kite login completed before cancellation/)).toBeVisible();
  expect(screen.getByText('Broker session saved')).toBeVisible();
  expect(screen.queryByText(/Broker login cancelled. No new login session/)).toBeNull();
});

it('fails closed if the active cancellation cannot be confirmed', async () => {
  state.api.post.mockResolvedValueOnce({ id:'cancel-unknown',account_id:'one',username:'AA001',
    phase:'awaiting_totp',message:'Enter code'});
  state.api.delete.mockResolvedValueOnce(undefined);
  state.api.get.mockRejectedValueOnce(Object.assign(new Error('Unknown attempt'),{status:503}));
  show();
  fireEvent.change(screen.getByLabelText('Broker account'), {target:{value:'one'}});
  fireEvent.click(screen.getByRole('button',{name:'Login with saved credentials'}));
  fireEvent.click(await screen.findByRole('button',{name:'Cancel broker login'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('final status is unknown');
  expect(screen.queryByText(/Broker login cancelled. No new login session/)).toBeNull();
  expect(state.api.delete).toHaveBeenCalledTimes(1);
});

it('fails closed with a recoverable message when the current access grant cannot be checked', async () => {
  const retry=vi.fn();
  const query=new QueryClient();
  render(<QueryClientProvider client={query}>
    <KiteAssistedLogin accountId="one" autoStart loginAllowed={false}
      loginAccessError onRetryLoginAccess={retry}/>
  </QueryClientProvider>);
  expect(screen.getByRole('status')).toHaveTextContent('permission could not be verified');
  expect(screen.getByRole('status')).toHaveTextContent('Sign-in is blocked');
  expect(screen.getByRole('button',{name:'Login with saved credentials'})).toBeDisabled();
  expect(screen.getByRole('button',{name:'Test saved credentials'})).toBeDisabled();
  expect(state.api.post).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:'Retry permission check'}));
  expect(retry).toHaveBeenCalledOnce();
  expect(state.api.post).not.toHaveBeenCalled();
});


it('does not open a second broker login if assisted login completes before manual handoff', async()=>{
  const manual=vi.fn();
  state.api.post.mockResolvedValueOnce({id:'switch-race',account_id:'one',username:'AA001',
    phase:'awaiting_totp',message:'Enter code'});
  state.api.delete.mockResolvedValueOnce(undefined);
  state.api.get.mockResolvedValueOnce({id:'switch-race',account_id:'one',username:'AA001',
    phase:'done',message:'Kite connection saved'});
  render(<QueryClientProvider client={new QueryClient()}>
    <KiteAssistedLogin onManualLogin={manual}/>
  </QueryClientProvider>);
  fireEvent.change(screen.getByLabelText('Broker account'),{target:{value:'one'}});
  fireEvent.click(screen.getByRole('button',{name:'Login with saved credentials'}));
  fireEvent.click(await screen.findByRole('button',{name:/Trouble getting a code/}));
  expect(await screen.findByText(/login completed before cancellation/)).toBeVisible();
  expect(manual).not.toHaveBeenCalled();
  expect(state.api.delete).toHaveBeenCalledTimes(1);
});

it('does not open official Kite while the assisted cancellation outcome remains unknown', async()=>{
  const manual=vi.fn();
  state.api.post.mockResolvedValueOnce({id:'switch-unknown',account_id:'one',username:'AA001',
    phase:'awaiting_totp',message:'Enter code'});
  state.api.delete.mockResolvedValueOnce(undefined);
  state.api.get.mockRejectedValueOnce(new Error('Backend unreachable'));
  render(<QueryClientProvider client={new QueryClient()}>
    <KiteAssistedLogin onManualLogin={manual}/>
  </QueryClientProvider>);
  fireEvent.change(screen.getByLabelText('Broker account'),{target:{value:'one'}});
  fireEvent.click(screen.getByRole('button',{name:'Login with saved credentials'}));
  fireEvent.click(await screen.findByRole('button',{name:/Trouble getting a code/}));
  expect(await screen.findByRole('alert')).toHaveTextContent('final status is unknown');
  expect(manual).not.toHaveBeenCalled();
  expect(state.api.delete).toHaveBeenCalledTimes(1);
});

it('Settings keeps verification after broker progress and scrolls the code field into view', async () => {
  const originalScroll = Element.prototype.scrollIntoView;
  const scroll = vi.fn();
  Element.prototype.scrollIntoView = scroll;
  try {
    state.api.post.mockResolvedValueOnce({
      id: 'settings-app-code', account_id: 'one', username: 'AA001',
      phase: 'awaiting_totp', credential_status: 'accepted',
      verification_method: 'Kite Mobile App Code',
      message: 'Kite accepted your password. Enter the Mobile App Code.',
    });
    render(<QueryClientProvider client={new QueryClient()}>
      <div className="bac-compact"><KiteAssistedLogin accountId="one" hideSelectorHeading onManualLogin={vi.fn()} /></div>
    </QueryClientProvider>);
    fireEvent.click(screen.getByRole('button', { name: 'Login with saved credentials' }));
    const input = await screen.findByLabelText('Kite Mobile App Code');
    const form = screen.getByRole('form', { name: 'Enter Kite verification code' });
    const progress = screen.getByText(/Kite accepted your password/).closest('.assisted-progress');
    expect(progress).not.toBeNull();
    expect(progress!.compareDocumentPosition(form) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(form).toContainElement(input);
    expect(input).toHaveAttribute('inputmode', 'numeric');
    expect(input).toHaveAttribute('maxlength', '6');
    await waitFor(() => expect(scroll).toHaveBeenCalledWith({ block: 'center', behavior: 'auto' }));
    const focus = vi.spyOn(input, 'focus');
    fireEvent.click(screen.getByRole('button', { name: 'Enter six-digit verification code' }));
    expect(focus).toHaveBeenCalledOnce();
    expect(scroll).toHaveBeenCalledTimes(2);
    expect(state.api.post).toHaveBeenCalledTimes(1);
  } finally {
    Element.prototype.scrollIntoView = originalScroll;
  }
});
