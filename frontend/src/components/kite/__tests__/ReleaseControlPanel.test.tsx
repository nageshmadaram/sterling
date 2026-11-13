import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {ReleaseControlPanel} from '../ReleaseControlPanel';

const api=vi.hoisted(()=>({get:vi.fn(),post:vi.fn()}));
vi.mock('../../../utils/api',()=>({api}));
const OLD='a'.repeat(40), LATEST='b'.repeat(40);
const status={
 observed_at_ms:1760000000000,status_age_ms:1000,github_main_sha:LATEST,fetched_main_sha:OLD,
 published_frontend_sha:OLD,public_frontend_sha:OLD,running_backend_sha:OLD,
 manager_running:true,manager_fresh:true,manager_tracks_main:true,backend_ready:true,gateway_running:true,
 public_verified:true,public_url:'https://sterlinghq.me',backend_ui_skew:'ok',failure_code:null,
 release_state:'behind',guidance:'New commit has not been fetched.',refresh_allowed:true,
 refresh_request_at_ms:null,refresh_checked_at_ms:null,refresh_consumed_at_ms:null,refresh_phase:'not_requested',github_checked_at_ms:null,refresh_effect:'request_only',backend_restart_available:false,
 broker_live_execution_changed:false,
};
beforeEach(()=>{vi.clearAllMocks();api.get.mockResolvedValue({...status});api.post.mockResolvedValue({accepted:true,requested_at_ms:1760000000100,outcome:'queued_not_deployed'});});
afterEach(()=>{cleanup();});

it('distinguishes GitHub main, fetched, public frontend and backend',async()=>{
 render(<ReleaseControlPanel/>);
 expect(await screen.findByText('An update is pending')).toBeInTheDocument();
 expect(screen.getByText('GitHub main')).toBeInTheDocument();
 expect(screen.getByText('Running backend')).toBeInTheDocument();
 expect(screen.getByText('GitHub has a commit not yet reflected in this manager\'s fetched main.')).toBeInTheDocument();
 expect(screen.getByRole('button',{name:'Fetch latest safely'})).toBeInTheDocument();
 expect(screen.getByText(/does not restart the backend/)).toBeInTheDocument();
});

it('never claims a successful deployment after accepting a fetch request',async()=>{
 render(<ReleaseControlPanel/>);
 fireEvent.click(await screen.findByRole('button',{name:'Fetch latest safely'}));
 await waitFor(()=>expect(api.post).toHaveBeenCalledWith('/api/v1/deployment/control/refresh',{}));
 expect(await screen.findByText(/Fetch requested. Publication is not confirmed/)).toBeInTheDocument();
 expect(screen.getByText('An update is pending')).toBeInTheDocument();
 expect(screen.queryByText('Successfully deployed')).not.toBeInTheDocument();
});

it('hides a release page from accounts without viewing rights',async()=>{
 api.get.mockRejectedValue(new Error('403 Forbidden'));
 render(<ReleaseControlPanel/>);
 await waitFor(()=>expect(screen.queryByRole('region',{name:'Release Control'})).not.toBeInTheDocument());
 expect(screen.queryByRole('button',{name:'Fetch latest safely'})).not.toBeInTheDocument();
});

it('keeps admin diagnostics visible when status verification fails',async()=>{
 api.get.mockRejectedValue(new Error('Network error'));
 render(<ReleaseControlPanel inAdministration/>);
 expect(await screen.findByRole('alert')).toHaveTextContent('Could not verify the deployment state');
 expect(screen.getByRole('heading',{name:'Release Control'})).toBeInTheDocument();
 expect(screen.getByRole('button',{name:'Check status'})).toBeInTheDocument();
});

it('does not show a fetch action when the server has not granted it',async()=>{
 api.get.mockResolvedValue({...status,refresh_allowed:false,release_state:'unverified'});
 render(<ReleaseControlPanel/>);
 expect(await screen.findByText('Release not fully verified')).toBeInTheDocument();
 expect(screen.queryByRole('button',{name:'Fetch latest safely'})).not.toBeInTheDocument();
 expect(screen.getByText(/Safe fetch is unavailable/)).toBeInTheDocument();
});
