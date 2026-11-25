import {beforeEach,afterEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {PreferenceGate} from '../PreferenceGate';

const mocked=vi.hoisted(()=>({
 prepare:vi.fn(async()=>{}),
 flush:vi.fn(async()=>{}),
 restore:vi.fn(async()=>{}),
 status:'pending' as 'loading'|'saved'|'pending'|'error',
 error:'',
 transient:false,
 since:0,
}));
vi.mock('../../../utils/startupPreparation',()=>({prepareStartupPreferences:mocked.prepare}));
vi.mock('../../../appearance/preferences',()=>({
 flushPreferences:mocked.flush,retryPreferenceRestore:mocked.restore,
 usePreferenceSync:()=>({state:mocked.status,error:mocked.error,transient:mocked.transient,since:mocked.since}),
}));
beforeEach(()=>{
 mocked.status='pending';mocked.error='';mocked.transient=false;mocked.since=0;
 mocked.prepare.mockClear();mocked.flush.mockClear();mocked.restore.mockClear();
});
afterEach(cleanup);
const show=()=>render(<PreferenceGate userId="owner-a"><div>Owner preferences restored</div></PreferenceGate>);

it.each(['loading','pending','saved'] as const)(
 'does not report a fictitious backend incompatibility for state %s',async state=>{
 mocked.status=state;
 show();
 await screen.findByText('Owner preferences restored');
 expect(screen.queryByRole('alert')).toBeNull();
 expect(screen.queryByText(/Backend \(.*\) is older than this UI/)).toBeNull();
 expect(mocked.flush).not.toHaveBeenCalled();
 expect(mocked.restore).not.toHaveBeenCalled();
});

it('retains a real HTTP 422 and retries only the owner preference outbox',async()=>{
 mocked.status='error';
 mocked.error='The backend rejected these settings (HTTP 422). Changes remain queued on this device.';
 show();
 await screen.findByText('Owner preferences restored');
 const alert=screen.getByTestId('sterling-preference-save-error');
 expect(alert).toHaveTextContent('HTTP 422');
 expect(alert).toHaveTextContent('Changes remain queued');
 fireEvent.click(screen.getByRole('button',{name:'Retry saving UI settings'}));
 await waitFor(()=>expect(mocked.restore).toHaveBeenCalledTimes(1));
 await waitFor(()=>expect(mocked.flush).toHaveBeenCalledTimes(1));
 expect(mocked.restore.mock.invocationCallOrder[0]).toBeLessThan(mocked.flush.mock.invocationCallOrder[0]);
 expect(alert).toBeInTheDocument();
});

it('never claims a failed remote restore is saved',async()=>{
 mocked.status='error';
 mocked.error='Preferences not saved to the database (HTTP 503). Local changes are preserved and retry automatically.';
 show();
 await screen.findByText('Owner preferences restored');
 expect(screen.getByRole('alert')).toHaveTextContent('HTTP 503');
 fireEvent.click(screen.getByRole('button',{name:'Retry saving UI settings'}));
 await waitFor(()=>expect(mocked.flush).toHaveBeenCalledTimes(1));
 expect(screen.getByRole('alert')).toHaveTextContent('HTTP 503');
 expect(screen.queryByText('Settings saved')).toBeNull();
});

it('stays quiet while Sterling restarts, then explains calmly without an alert',async()=>{
 mocked.status='error';mocked.transient=true;mocked.since=Date.now();
 mocked.error='Sterling could not be reached (HTTP 503), for example while it restarts for an update.';
 show();
 await screen.findByText('Owner preferences restored');
 expect(screen.queryByTestId('sterling-preference-save-error')).toBeNull();
 cleanup();
 mocked.since=Date.now()-31_000;
 show();
 await screen.findByText('Owner preferences restored');
 const notice=screen.getByTestId('sterling-preference-save-error');
 expect(notice).toHaveAttribute('role','status');
 expect(notice).toHaveTextContent('Settings will sync when SterlingHQ is back');
 expect(notice).not.toHaveTextContent(/database storage/i);
});
