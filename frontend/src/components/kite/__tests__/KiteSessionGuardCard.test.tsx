import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, cleanup, act } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

let status: Record<string, unknown> = {};
let ownedAccounts: Array<{ id: string; connected: boolean; token_expires_at_ms?: number }> = [];
const openKiteLogin = vi.fn();
const logoutKite = vi.fn();
let logoutError: Error | null = null;
const retrySession = vi.fn();
const resetLogin = vi.fn();
const generateSession = vi.fn();
const activateAccount = vi.fn();
let loginPhase = 'idle';

vi.mock('../../../hooks/useKite', () => ({
  useKiteAccounts: () => ({data:{accounts:ownedAccounts,active_id:'a1'}}),
  useActivateKiteAccount: () => ({mutate: activateAccount, isPending:false, error:null}),
  useKiteStatus: () => ({ data: status, isFetching: false, refetch: retrySession }),
  useKiteAuthBroadcast: () => {},
  useGenerateKiteSession: () => ({ mutate: generateSession, isPending: false }),
  useOpenKiteLogin: () => ({ open: openKiteLogin, opening: loginPhase === 'waiting', phase: loginPhase, error: null, dismiss: resetLogin }),
  useKiteLogout: () => ({ mutate: logoutKite, isPending: false, error: logoutError }),
  useRefreshKiteSession: () => ({ mutate: vi.fn(), isPending: false }),
}));

vi.mock('../KiteAssistedLogin', () => ({ KiteAssistedLogin: ({onSaved}: {onSaved?: (id: string) => void}) => <div>Assisted broker login<button type="button" onClick={() => onSaved?.('a1')}>Simulate saved session</button></div> }));

import { KiteSessionGuard } from '../KiteSessionGuard';
import { useKiteStatusCardStore } from '../../../store/useKiteStatusCardStore';

function renderGuard(onOpenAccountSettings = vi.fn()) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <KiteSessionGuard onOpenAccountSettings={onOpenAccountSettings} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  sessionStorage.clear();
  openKiteLogin.mockClear();
  retrySession.mockClear();
  resetLogin.mockClear();
  generateSession.mockClear();
  activateAccount.mockClear();
  loginPhase = 'idle';
  logoutError = null;
  useKiteStatusCardStore.setState({ isOpen: false });
  status = { connected: false, account_id: 'a1', user_name: 'TestUser' };
  ownedAccounts = [];
});

describe('KiteSessionGuard floating card popover', () => {
  it('does not show offline after the login receipt while session verification is pending', () => {
    status = {connected:false, account_id:'a1', user_name:'TestUser'};
    renderGuard();
    act(() => useKiteStatusCardStore.getState().openCard());
    fireEvent.click(screen.getByRole('button', {name:'Simulate saved session'}));
    expect(screen.getByText('Kite session saved · verifying')).toBeInTheDocument();
    expect(screen.getByText('VERIFYING')).toBeInTheDocument();
    expect(screen.queryByText('Sign in to connect your broker account.')).toBeNull();
    expect(screen.queryByText('Zerodha Kite Active')).toBeNull();
    expect(retrySession).toHaveBeenCalled();
  });
  it('prioritizes verifying a persisted saved token over a second sign-in form', () => {
    ownedAccounts = [{id:'a1', connected:true, token_expires_at_ms:Date.now() + 60000}];
    status = {connected:false, account_id:'a1', message:'Kite validation in progress'};
    renderGuard();
    act(() => useKiteStatusCardStore.getState().openCard());
    expect(screen.getByText('Kite session saved · unverified')).toBeInTheDocument();
    expect(screen.queryByText('Zerodha Kite Offline')).toBeNull();
    expect(screen.queryByText('Assisted broker login')).toBeNull();
    expect(screen.getByRole('button', {name:'Verify broker connection'})).toBeEnabled();
    fireEvent.click(screen.getByRole('button', {name:'Re-login if verification fails'}));
    expect(screen.getByText('Assisted broker login')).toBeInTheDocument();
  });

  it('offers a guarded explicit account switch after login to an inactive account', () => {
    status = {connected:false, account_id:'a2', user_name:'Another account'};
    renderGuard();
    act(() => useKiteStatusCardStore.getState().openCard());
    fireEvent.click(screen.getByRole('button', {name:'Simulate saved session'}));
    expect(screen.getByText(/different broker account than the active one/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', {name:'Make saved broker account active'}));
    expect(activateAccount).toHaveBeenCalledWith(
      'a1', expect.objectContaining({onSuccess:expect.any(Function)}),
    );
  });

  it('offers broker logout from the connected footer card', () => {
    status = { connected: true, account_id: 'a1', user_name: 'TestUser' };
    renderGuard();
    act(() => useKiteStatusCardStore.getState().openCard());
    expect(screen.queryByText('Access Token')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Log out' }));
    expect(logoutKite).toHaveBeenCalledWith(undefined, expect.objectContaining({ onSuccess: expect.any(Function) }));
  });
  it('does not offer logout when disconnected', () => {
    renderGuard();
    act(() => useKiteStatusCardStore.getState().openCard());
    expect(screen.queryByRole('button', { name: 'Log out' })).toBeNull();
    expect(screen.queryByText('Access Token')).not.toBeInTheDocument();
  });

  it('distinguishes waiting for broker sign-in from opening the login window', () => {
    loginPhase = 'waiting';
    renderGuard();
    act(() => useKiteStatusCardStore.getState().openCard());
    expect(screen.getByRole('button', { name: 'Finish login in the Kite window' })).toBeDisabled();
    expect(screen.queryByText('Opening Login…')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Start login again' }));
    expect(resetLogin).toHaveBeenCalledTimes(1);
  });
  it('shows a settled permission error without claiming expiry or spinning forever', () => {
    status = { connected: false, transient: true, account_id: 'a1', message: 'Could not reach Kite to check the session: Insufficient permission for that call.' };
    renderGuard();
    act(() => useKiteStatusCardStore.getState().openCard());
    expect(screen.getByText('Kite access denied')).toBeInTheDocument();
    expect(screen.getByLabelText('Kite session unverified')).toHaveTextContent('UNVERIFIED');
    expect(screen.getByText('Broker connection')).toBeInTheDocument();
    expect(screen.queryByText('Checking Kite session…')).toBeNull();
    expect(screen.queryByText('No Account Logged In')).toBeNull();
    expect(document.querySelector('.mls-progress-runner')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Retry session check' }));
    expect(retrySession).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('button', { name: /Manual Kite login/i }));
    expect(openKiteLogin).toHaveBeenCalledTimes(1);
  });

  it('shows a completed network error with a retry action', () => {
    status = { connected: false, transient: true, account_id: 'a1', message: 'Kite request timed out.' };
    renderGuard();
    act(() => useKiteStatusCardStore.getState().openCard());
    expect(screen.getByText('Kite session check unavailable')).toBeInTheDocument();
    expect(screen.getByText('Kite request timed out.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Retry session check' })).toBeEnabled();
  });


  it('keeps Kite login reachable while the broker session is offline', () => {
    renderGuard();
    act(() => useKiteStatusCardStore.getState().openCard());
    const login = screen.getByRole('button', { name: /Manual Kite login/i });
    expect(login).toBeEnabled();
    fireEvent.click(login);
    expect(openKiteLogin).toHaveBeenCalledTimes(1);
  });

  it('sends the full failed callback address for secure server-side mobile recovery', () => {
    renderGuard();
    act(() => useKiteStatusCardStore.getState().openCard());
    const callback = 'http://localhost:8000/api/v1/kite/callback?request_token=fresh&state=signed';
    const input = screen.getByPlaceholderText('Full callback URL or request_token');
    expect(input).toHaveAttribute('autocapitalize', 'none');
    fireEvent.change(input, { target: { value: callback } });
    fireEvent.click(screen.getByRole('button', { name: 'Connect' }));
    expect(generateSession).toHaveBeenCalledWith(
      { request_token: callback, account_id: 'a1' },
      expect.objectContaining({ onSuccess: expect.any(Function) }),
    );
  });


  it('keeps the 95dvh resize grip for the offline login flow', () => {
    renderGuard();
    act(() => useKiteStatusCardStore.getState().openCard());
    const dialog = screen.getByRole('dialog', { name: 'Zerodha Kite Status' });
    expect(dialog).toHaveAttribute('data-layout', 'full');
    expect(screen.getByRole('slider', { name: 'Kite status window height' })).toHaveAttribute('aria-valuenow', '95');
  });

  it('shows a position-specific safety explanation and never circumvents backend logout refusal', () => {
    status = { connected: true, account_id: 'a1', user_name: 'TestUser' };
    logoutError = new Error('Kite logout refused because broker flatness cannot be proved: broker still holds position(s): JUBLFOOD26NOV480CE');
    renderGuard();
    act(() => useKiteStatusCardStore.getState().openCard());
    expect(screen.getByRole('alert', { name: 'Kite logout blocked by broker exposure' })).toBeInTheDocument();
    expect(screen.getByText('JUBLFOOD26NOV480CE')).toBeInTheDocument();
    expect(screen.getByText(/Positions, Orders, GTT and protective orders/)).toBeInTheDocument();
    const link = screen.getByRole('link', { name: /Review in Kite/ });
    expect(link).toHaveAttribute('href','https://kite.zerodha.com/');
    expect(link).toHaveAttribute('rel','noopener noreferrer');
    expect(logoutKite).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Close window — stay connected' }));
    expect(useKiteStatusCardStore.getState().isOpen).toBe(false);
    expect(logoutKite).not.toHaveBeenCalled();
  });

  it('shows general logout refusals without fabricating a position', () => {
    status = { connected: true, account_id: 'a1', user_name: 'TestUser' };
    logoutError = new Error('Kite logout refused because broker flatness cannot be proved: broker still has live/pending order(s): 1452');
    renderGuard();
    act(() => useKiteStatusCardStore.getState().openCard());
    expect(screen.getByRole('alert', { name: 'Kite logout blocked by broker exposure' })).toBeInTheDocument();
    expect(screen.queryByText(/Open broker position:/)).toBeNull();
    expect(logoutKite).not.toHaveBeenCalled();
  });

  it('does not block cold load when Kite is offline', () => {
    renderGuard();
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('resizes its Wind Down-style scrollable broker sheet without changing session state',()=>{
    status={connected:true,user_name:'TestUser',account_id:'a1'};
    renderGuard();
    act(()=>useKiteStatusCardStore.getState().openCard());
    const dialog=screen.getByRole('dialog',{name:'Zerodha Kite Status'});
    const panel=dialog.querySelector('.kite-session-panel');
    expect(panel).toHaveClass('kite-sheet-panel');
    expect(panel).toHaveAttribute('data-layout','compact');
    expect(dialog).toHaveAttribute('data-layout','compact');
    expect(panel?.querySelector('.kite-session-body')).toBeInTheDocument();
    expect(screen.queryByRole('slider',{name:'Kite status window height'})).toBeNull();
    expect(screen.getByText('Connection diagnostics').closest('details')).not.toHaveAttribute('open');
    expect((panel as HTMLElement).style.getPropertyValue('--kite-sheet-height')).toBe('95dvh');
    expect(screen.getByText('Zerodha Kite Active')).toBeInTheDocument();
    expect(logoutKite).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button',{name:'Close broker status'}));
    expect(useKiteStatusCardStore.getState().isOpen).toBe(false);
  });

  it('can be toggled open via useKiteStatusCardStore when connected', () => {
    status = { connected: true, user_name: 'Madaram', account_id: 'a1' };
    renderGuard();
    expect(screen.queryByText('Zerodha Kite Active')).toBeNull();

    act(() => {
      useKiteStatusCardStore.getState().openCard();
    });

    expect(screen.getByText('Zerodha Kite Active')).toBeInTheDocument();
    expect(screen.getByText(/Signed in as Madaram/i)).toBeInTheDocument();
  });

  it('invokes onOpenAccountSettings and closes card when Account Settings link is clicked', () => {
    const onOpenAccountSettings = vi.fn();
    renderGuard(onOpenAccountSettings);
    act(() => useKiteStatusCardStore.getState().openCard());

    const link = screen.getByRole('button', { name: /Account & API Settings/i });
    fireEvent.click(link);

    expect(onOpenAccountSettings).toHaveBeenCalledTimes(1);
    expect(useKiteStatusCardStore.getState().isOpen).toBe(false);
  });
});
