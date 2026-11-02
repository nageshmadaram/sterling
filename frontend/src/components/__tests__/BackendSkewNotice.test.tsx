import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {BackendSkewNotice,provesPreferenceApiCompatibility,type RuntimeIdentity,type ReleaseCompat} from '../BackendSkewNotice';
const ui='a164fcd8014a533df4b47a2edb2abae6c19dffa1',backend='8fa98e3f879491f9914c5da04af45ecefcb13ddb';
const mock=vi.hoisted(()=>({get:vi.fn(),flush:vi.fn(async()=>{}),restore:vi.fn(async()=>{}),
 syncState:'pending' as 'loading'|'saved'|'pending'|'error',syncError:''}));
vi.mock('../../utils/api',()=>({api:{get:mock.get}}));
vi.mock('../../appearance/preferences',()=>({
 flushPreferences:mock.flush,retryPreferenceRestore:mock.restore,
 usePreferenceSync:(select:(state:{state:'loading'|'saved'|'pending'|'error';error:string})=>unknown)=>
  select({state:mock.syncState,error:mock.syncError}),
}));
const show=(built=ui,sourceFingerprint='')=>render(<QueryClientProvider client={new QueryClient()}><BackendSkewNotice built={built} sourceFingerprint={sourceFingerprint}/></QueryClientProvider>);
const answer=(status:ReleaseCompat['status'])=>mock.get.mockResolvedValue({backend_sha:backend,frontend_sha:ui,status});
beforeEach(()=>{mock.get.mockReset();mock.flush.mockClear();mock.restore.mockClear();mock.syncState='pending';mock.syncError='';});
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
 'explicitly retries only server-validated UI preferences when release status is %s',async status=>{
 mock.get
  .mockResolvedValueOnce({backend_sha:backend,frontend_sha:ui,status:'backend_older'})
  .mockResolvedValueOnce({backend_sha:backend,frontend_sha:ui,status});
 show();
 expect(await screen.findByTestId('sterling-backend-skew')).toBeInTheDocument();
 fireEvent.click(screen.getByRole('button',{name:'Check backend compatibility and retry settings'}));
 await vi.waitFor(()=>expect(mock.get).toHaveBeenCalledTimes(2));
 await vi.waitFor(()=>expect(mock.restore).toHaveBeenCalledTimes(1));
 expect(mock.flush).toHaveBeenCalledTimes(1);
 // A retry is not a server acknowledgement. The unsaved notice remains.
 expect(screen.getByTestId('sterling-backend-skew')).toBeInTheDocument();
 if(status==='unknown')expect(screen.getByTestId('sterling-backend-skew')).toHaveTextContent('Backend compatibility unverified');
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

const fingerprint='b'.repeat(64);
const cleanIdentity:RuntimeIdentity={
 checkout_sha_at_start:backend,source_sha256_at_start:fingerprint,
 source_dirty_at_start:false,api_contract:'sterling-api-v1',
 blockers:['frontend_backend_release_mismatch','backend_checkout_changed_since_start'],
};
const older:ReleaseCompat={backend_sha:backend,frontend_sha:ui,status:'backend_older'};

it('accepts UI-only preference compatibility when immutable source and runtime identity match',()=>{
 expect(provesPreferenceApiCompatibility(older,cleanIdentity,ui,fingerprint)).toBe(true);
});

it.each([
 ['source changed',{...cleanIdentity,source_sha256_at_start:'c'.repeat(64)}],
 ['boot was dirty',{...cleanIdentity,source_dirty_at_start:true}],
 ['contract differs',{...cleanIdentity,api_contract:'other-api'}],
 ['unverified blocker',{...cleanIdentity,blockers:['backend_source_changed_since_start']}],
 ['declared release differs',{...cleanIdentity,declared_runtime_sha:'c'.repeat(40)}],
 ['startup SHA differs',{...cleanIdentity,checkout_sha_at_start:'c'.repeat(40)}],
 ['missing blockers',{...cleanIdentity,blockers:undefined}],
] as const)('rejects preference proof if %s',(_label,identity)=>{
 expect(provesPreferenceApiCompatibility(older,identity,ui,fingerprint)).toBe(false);
});

it('automatically retries only the UI preference outbox after authentic source proof',async()=>{
 mock.get.mockImplementation(async(path:string)=>
  path.startsWith('/api/v1/ops/runtime-identity')?cleanIdentity:older);
 show(ui,fingerprint);
 await vi.waitFor(()=>expect(mock.restore).toHaveBeenCalledTimes(1));
 await vi.waitFor(()=>expect(mock.flush).toHaveBeenCalledTimes(1));
 // Git/source equivalence alone is not proof that a particular preference
 // write was accepted. Only the preference sync store can hide this warning.
 expect(screen.getByTestId('sterling-backend-skew')).toBeInTheDocument();
 expect(mock.get).toHaveBeenCalledWith('/api/v1/ops/runtime-identity?frontend_sha='+
  ui+'&frontend_contract=sterling-api-v1');
});

it('retains warning and never retries preferences with unverified runtime source',async()=>{
 mock.get.mockImplementation(async(path:string)=>
  path.startsWith('/api/v1/ops/runtime-identity')
   ?{...cleanIdentity,source_dirty_at_start:true}:older);
 show(ui,fingerprint);
 expect(await screen.findByTestId('sterling-backend-skew')).toBeInTheDocument();
 await vi.waitFor(()=>expect(mock.get).toHaveBeenCalledTimes(2));
 expect(mock.restore).not.toHaveBeenCalled();
 expect(mock.flush).not.toHaveBeenCalled();
});

it('does not make a runtime-identity request without an immutable fingerprint',async()=>{
 answer('backend_older');show();
 expect(await screen.findByTestId('sterling-backend-skew')).toBeInTheDocument();
 expect(mock.get).toHaveBeenCalledTimes(1);
});

it('suppresses SHA-only false alarms when actual owner preferences are saved',async()=>{
 mock.syncState='saved';
 answer('backend_older');show();
 await vi.waitFor(()=>expect(mock.get).toHaveBeenCalledTimes(1));
 expect(screen.queryByTestId('sterling-backend-skew')).toBeNull();
 // No duplicate writes are needed when the owner outbox is already settled.
 expect(mock.restore).not.toHaveBeenCalled();
 expect(mock.flush).not.toHaveBeenCalled();
});

it('keeps a real HTTP 422 visible even when full source fingerprints agree',async()=>{
 mock.syncState='error';
 mock.syncError='The backend rejected these settings (HTTP 422). Changes remain queued on this device.';
 mock.get.mockImplementation(async(path:string)=>
  path.startsWith('/api/v1/ops/runtime-identity')?cleanIdentity:older);
 show(ui,fingerprint);
 const notice=await screen.findByTestId('sterling-backend-skew');
 await vi.waitFor(()=>expect(mock.get).toHaveBeenCalledTimes(2));
 expect(notice).toHaveTextContent('HTTP 422');
 expect(notice).toHaveTextContent('Changes remain queued');
 await vi.waitFor(()=>expect(mock.restore).toHaveBeenCalledTimes(1));
 expect(notice).toBeInTheDocument();
});
