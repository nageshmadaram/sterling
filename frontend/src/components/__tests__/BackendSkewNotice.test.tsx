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

it.each(['ok','unknown'] as const)('stays silent when compatibility is %s',async status=>{
 answer(status);show();
 await vi.waitFor(()=>expect(mock.get).toHaveBeenCalled());
 expect(screen.queryByTestId('sterling-backend-skew')).toBeNull();
});

it('does not permanently dismiss a newly published UI mismatch',async()=>{
 answer('backend_older');
 const view=show(ui);
 expect(await screen.findByTestId('sterling-backend-skew')).toBeInTheDocument();
 fireEvent.click(screen.getByRole('button',{name:'Dismiss backend version notice'}));
 expect(screen.queryByTestId('sterling-backend-skew')).toBeNull();
 const updated='b164fcd8014a533df4b47a2edb2abae6c19dffa1';
 view.rerender(<QueryClientProvider client={new QueryClient()}><BackendSkewNotice built={updated}/></QueryClientProvider>);
 expect(await screen.findByTestId('sterling-backend-skew')).toBeInTheDocument();
});

it('does not ask about dev or unknown builds',()=>{
 show('UNKNOWN');
 expect(mock.get).not.toHaveBeenCalled();
});

it('rechecks backend status and safely retries queued changes after backend recovery',async()=>{
 mock.get.mockResolvedValueOnce({backend_sha:backend,frontend_sha:ui,status:'backend_older'});
 mock.get.mockResolvedValueOnce({backend_sha:ui,frontend_sha:ui,status:'ok'});
 show();
 expect(await screen.findByTestId('sterling-backend-skew')).toBeInTheDocument();
 fireEvent.click(screen.getByRole('button',{name:'Check backend compatibility and retry settings'}));
 await vi.waitFor(()=>expect(mock.get).toHaveBeenCalledTimes(2));
 await vi.waitFor(()=>expect(mock.restore).toHaveBeenCalledTimes(1));
 expect(mock.flush).toHaveBeenCalledTimes(1);
 expect(screen.queryByTestId('sterling-backend-skew')).toBeNull();
});
it('does not retry writes when the refreshed backend compatibility is unknown',async()=>{
 mock.get.mockResolvedValueOnce({backend_sha:backend,frontend_sha:ui,status:'backend_older'});
 mock.get.mockResolvedValueOnce({backend_sha:backend,frontend_sha:ui,status:'unknown'});
 show();
 expect(await screen.findByTestId('sterling-backend-skew')).toBeInTheDocument();
 fireEvent.click(screen.getByRole('button',{name:'Check backend compatibility and retry settings'}));
 await vi.waitFor(()=>expect(mock.get).toHaveBeenCalledTimes(2));
 expect(mock.restore).not.toHaveBeenCalled();
 expect(mock.flush).not.toHaveBeenCalled();
});

it('checks but does not flood an already-known older backend with rejected writes',async()=>{
 answer('backend_older');show();
 expect(await screen.findByTestId('sterling-backend-skew')).toBeInTheDocument();
 fireEvent.click(screen.getByRole('button',{name:'Check backend compatibility and retry settings'}));
 await vi.waitFor(()=>expect(mock.get).toHaveBeenCalledTimes(2));
 expect(mock.restore).not.toHaveBeenCalled();
 expect(mock.flush).not.toHaveBeenCalled();
});
