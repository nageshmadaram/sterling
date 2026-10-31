import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {BackendSkewNotice,type ReleaseCompat} from '../BackendSkewNotice';
const ui='a164fcd8014a533df4b47a2edb2abae6c19dffa1',backend='8fa98e3f879491f9914c5da04af45ecefcb13ddb';
const mock=vi.hoisted(()=>({get:vi.fn(),flush:vi.fn(async()=>{}),restore:vi.fn(async()=>{})}));
vi.mock('../../utils/api',()=>({api:{get:mock.get}}));
vi.mock('../../appearance/preferences',()=>({flushPreferences:mock.flush,retryPreferenceRestore:mock.restore}));
const show=(built=ui)=>render(<QueryClientProvider client={new QueryClient()}><BackendSkewNotice built={built}/></QueryClientProvider>);
const answer=(status:ReleaseCompat['status'])=>mock.get.mockResolvedValue({backend_sha:backend,frontend_sha:ui,status});
beforeEach(()=>{mock.get.mockReset();mock.flush.mockClear();mock.restore.mockClear();});
afterEach(cleanup);

it('warns, without blocking, when the backend predates this UI build',async()=>{
 answer('backend_older');show();
 expect(await screen.findByTestId('sterling-backend-skew')).toHaveTextContent('Backend (8fa98e3f) is older than this UI');
 expect(mock.get).toHaveBeenCalledWith('/api/v1/auth/preferences/release-compat?frontend_sha='+ui);
 fireEvent.click(screen.getByRole('button',{name:'Dismiss backend version notice'}));
 expect(screen.queryByTestId('sterling-backend-skew')).toBeNull();
});

it('stays silent when compatibility is proven ok',async()=>{
 answer('ok');show();
 await vi.waitFor(()=>expect(mock.get).toHaveBeenCalled());
 expect(screen.queryByTestId('sterling-backend-skew')).toBeNull();
});

it('shows an actionable warning when compatibility cannot be verified',async()=>{
 answer('unknown');show();
 expect(await screen.findByTestId('sterling-backend-skew')).toHaveTextContent('Backend compatibility unverified');
 expect(screen.getByTestId('sterling-backend-skew')).toHaveAttribute('title',expect.stringContaining('could not be verified'));
 expect(mock.flush).not.toHaveBeenCalled();
});

it('does not ask about dev or unknown builds',()=>{
 show('UNKNOWN');
 expect(mock.get).not.toHaveBeenCalled();
});

it('rechecks backend status and retries only after a confirmed upgrade',async()=>{
 mock.get
  .mockResolvedValueOnce({backend_sha:backend,frontend_sha:ui,status:'backend_older'})
  .mockResolvedValueOnce({backend_sha:ui,frontend_sha:ui,status:'ok'});
 show();
 expect(await screen.findByTestId('sterling-backend-skew')).toBeInTheDocument();
 fireEvent.click(screen.getByRole('button',{name:'Check backend compatibility and retry settings'}));
 await vi.waitFor(()=>expect(mock.get).toHaveBeenCalledTimes(2));
 await vi.waitFor(()=>expect(mock.restore).toHaveBeenCalledTimes(1));
 expect(mock.flush).toHaveBeenCalledTimes(1);
});

it.each(['backend_older','unknown'] as const)(
 'never retries settings when fresh backend compatibility is %s',async status=>{
 mock.get
  .mockResolvedValueOnce({backend_sha:backend,frontend_sha:ui,status:'backend_older'})
  .mockResolvedValueOnce({backend_sha:backend,frontend_sha:ui,status});
 show();
 expect(await screen.findByTestId('sterling-backend-skew')).toBeInTheDocument();
 fireEvent.click(screen.getByRole('button',{name:'Check backend compatibility and retry settings'}));
 await vi.waitFor(()=>expect(mock.get).toHaveBeenCalledTimes(2));
 await vi.waitFor(()=>expect(screen.getByRole('button',{name:'Check backend compatibility and retry settings'})).not.toBeDisabled());
 if(status==='unknown')expect(screen.getByTestId('sterling-backend-skew')).toHaveTextContent('Backend compatibility unverified');
 expect(mock.restore).not.toHaveBeenCalled();
 expect(mock.flush).not.toHaveBeenCalled();
});

it('shows a previously dismissed incompatibility again for a newly published UI',async()=>{
 answer('backend_older');
 const mounted=show();
 expect(await screen.findByTestId('sterling-backend-skew')).toBeInTheDocument();
 fireEvent.click(screen.getByRole('button',{name:'Dismiss backend version notice'}));
 expect(screen.queryByTestId('sterling-backend-skew')).toBeNull();
 const newer='b164fcd8014a533df4b47a2edb2abae6c19dffa1';
 mounted.rerender(<QueryClientProvider client={new QueryClient()}><BackendSkewNotice built={newer}/></QueryClientProvider>);
 expect(await screen.findByTestId('sterling-backend-skew')).toBeInTheDocument();
});
