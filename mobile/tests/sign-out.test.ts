import {beforeEach, afterEach, expect, it, vi} from 'vitest';
const state = vi.hoisted(() => ({
  apiHost: 'https://sterling.example', authToken: 'synthetic-access', refreshToken: 'synthetic-refresh',
  setSession(access: string, refresh: string) { this.authToken = access; this.refreshToken = refresh; },
}));
const stopRetryLoop = vi.hoisted(() => vi.fn());
vi.mock('../src/store/useStore', () => ({useStore: {getState: () => state}}));
vi.mock('../src/services/preferences', () => ({stopRetryLoop}));
import {signOutAndRevoke} from '../src/services/signOut';
let network: ReturnType<typeof vi.fn>;
beforeEach(() => {
  state.authToken='synthetic-access';state.refreshToken='synthetic-refresh';
  stopRetryLoop.mockClear();network=vi.fn();vi.stubGlobal('fetch',network);
});
afterEach(() => vi.unstubAllGlobals());
it('revokes using the current bearer and clears both local credentials', async () => {
  network.mockResolvedValueOnce(new Response('{}',{status:200}));
  await expect(signOutAndRevoke()).resolves.toBe(true);
  expect(network).toHaveBeenCalledTimes(1);
  expect(network.mock.calls[0][0]).toContain('/api/v1/auth/logout');
  expect(network.mock.calls[0][1].headers.Authorization).toBe('Bearer synthetic-access');
  expect(state.authToken).toBe(''); expect(state.refreshToken).toBe('');
  expect(stopRetryLoop).toHaveBeenCalledTimes(1);
});
it('clears device credentials on network failure without claiming revocation', async () => {
  network.mockRejectedValueOnce(new Error('network down'));
  await expect(signOutAndRevoke()).resolves.toBe(false);
  expect(state.authToken).toBe(''); expect(state.refreshToken).toBe('');
});
it('an old logout completion cannot erase a newly authenticated session', async () => {
  let done: (response: Response) => void = () => {};
  network.mockReturnValueOnce(new Promise<Response>(resolve => {done=resolve;}));
  const pending=signOutAndRevoke();
  state.authToken='synthetic-new';state.refreshToken='synthetic-new-refresh';
  done(new Response('{}',{status:200}));
  await pending;
  expect(state.authToken).toBe('synthetic-new');
  expect(state.refreshToken).toBe('synthetic-new-refresh');
  expect(stopRetryLoop).not.toHaveBeenCalled();
});
