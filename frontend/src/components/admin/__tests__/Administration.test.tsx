import {cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import Administration from '../../../pages/Administration';
import {ConfirmProvider} from '../../kite/ConfirmDialog';
import {resetDraftGuard} from '../../kite/config/unsavedDraftGuard';
const api=vi.hoisted(()=>({get:vi.fn(),put:vi.fn(),patch:vi.fn(),post:vi.fn(),delete:vi.fn()}));
vi.mock('../../../utils/api',()=>({api}));
const sections={brokers:{visible:false,grants:[]},telegram:{visible:false,grants:[]},integrations:{visible:false,grants:[]},releases:{visible:false,grants:[]}};
const capabilities={administrator:true,active:true,revision:0,sections};
const member={id:'member',username:'Member',active:true,role:'user',features:{kite:false,radio:false,tv:false},revision:3,activity:[],brokers:[],telegram:[],online:false,last_login_ms:null};
beforeEach(()=>{vi.resetAllMocks();api.get.mockImplementation(async(url:string)=>{
 if(url==='/api/v1/settings/capabilities')return capabilities;
 if(url==='/api/v1/admin/directory')return {users:[member],brokers:[]};
 if(url==='/api/v1/auth/users')return {current_user_id:'admin',users:[member]};
 if(url==='/api/v1/admin/access-requests')return {requests:[]};
 if(url==='/api/v1/admin/telegram-user/settings')return {configured:false,token_set:false,username:'',bot_link:'',source:'none',worker_state:'unconfigured'};
 if(url==='/api/v1/admin/telegram-user/users')return {users:[],features:[]};
 if(url.endsWith('/features'))return {user_id:'member',revision:3,features:member.features};
 if(url.endsWith('/configuration-access'))return {...capabilities,user_id:'member',administrator:false};
 throw Error(url);
});});
afterEach(()=>{cleanup();resetDraftGuard();vi.restoreAllMocks();});
function show(){render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><ConfirmProvider><Administration/></ConfirmProvider></QueryClientProvider>);}
it('shows access and connection ownership beside a selectable user, without a user combobox',async()=>{
 show();
 // Permission and directory requests settle separately; select only a loaded row.
 const memberRow=(await screen.findByLabelText('Select Member',{}, {timeout:3000})).closest('.directory-person') as HTMLElement;
 fireEvent.click(within(memberRow).getByRole('button'));
 await screen.findByRole('heading',{name:'Member'});
 expect(screen.getByRole('combobox',{name:'Account status'})).toBeVisible();expect(screen.getByText('None assigned')).toBeVisible();
 fireEvent.click(screen.getByRole('button',{name:'Activity'}));expect(await screen.findByText('No activity recorded.')).toBeVisible();
 expect(api.get.mock.calls.every(([url])=>!url.includes('/kite'))).toBe(true);
});
it('submits a bulk grant with the observed policy revision',async()=>{api.patch.mockResolvedValue({updated:1});show();fireEvent.click(await screen.findByLabelText('Select Member'));fireEvent.click(screen.getAllByRole('button',{name:'Enable'})[0]);await waitFor(()=>expect(api.patch).toHaveBeenCalledWith('/api/v1/admin/directory/access',{users:[{user_id:'member',expected_revision:3}],features:{kite:true}}));});
it('denies ordinary users before fetching the directory',async()=>{api.get.mockResolvedValue({...capabilities,administrator:false});show();await screen.findByRole('alert');expect(api.get).not.toHaveBeenCalledWith('/api/v1/admin/directory');});

it('shows actual GitHub viewing status and opens that user’s access editor',async()=>{
 show();await screen.findByRole('heading',{name:'Member'});
 const summary=document.querySelector('.directory-github-access')! as HTMLElement;
 await waitFor(()=>expect(within(summary).getByText('Disabled')).toBeVisible());
 fireEvent.click(within(summary).getByRole('button',{name:'Edit GitHub access'}));
 expect(await screen.findByRole('checkbox',{name:'Allow GitHub viewing'})).not.toBeChecked();
 expect(api.put).not.toHaveBeenCalled();
});
it('reports an inactive GitHub account before administrator status',async()=>{
 const original=api.get.getMockImplementation()!;
 api.get.mockImplementation(async(url:string)=>url.endsWith('/configuration-access')
  ?{...capabilities,user_id:'member',active:false}:original(url));
 show();await screen.findByRole('heading',{name:'Member'});
 await waitFor(()=>expect(document.querySelector('.directory-github-access')).toHaveTextContent('Inactive'));
 expect(document.querySelector('.directory-github-access')).toHaveAttribute('data-enabled','false');
});
it('refuses another user’s cached GitHub policy as the selected user’s status',async()=>{
 const original=api.get.getMockImplementation()!;
 api.get.mockImplementation(async(url:string)=>url.endsWith('/configuration-access')
  ?{...capabilities,user_id:'another-user'}:original(url));
 show();await screen.findByRole('heading',{name:'Member'});
 await waitFor(()=>expect(document.querySelector('.directory-github-access')).toHaveTextContent('Unavailable'));
 expect(screen.getByRole('button',{name:'Retry GitHub access'})).toBeVisible();
});

it('opens creation with access controls directly from the directory',async()=>{show();fireEvent.click(await screen.findByRole('button',{name:'Add user'}));expect(await screen.findByRole('form',{name:'Create Sterling user'})).toBeVisible();expect(screen.getByLabelText('Allow tv access')).toBeVisible();expect(screen.getByLabelText('Telegram settings')).toBeVisible();});
it('filters users by name and exposes an empty search state',async()=>{show();fireEvent.change(await screen.findByRole('searchbox',{name:'Find a user'}),{target:{value:'no-such-member'}});expect(screen.queryByLabelText('Select Member')).toBeNull();expect(screen.getByText('No users match your search.')).toBeVisible();});
it('offers the system Telegram bot on the administrator\'s Telegram tab only',async()=>{
 const admin={...member,id:'default',username:'admin',role:'admin'};
 const base=api.get.getMockImplementation()!;
 api.get.mockImplementation(async(url:string)=>{
  if(url==='/api/v1/admin/directory')return {users:[admin],brokers:[]};
  if(url==='/api/v1/kite/telegram/system')return {configured:true,token_hint:'oldXYZ',chat_id:'4242',source:'database',env_overrides:{bot_token:false,chat_id:false},verified:true};
  if(url.endsWith('/telegram'))return {targets:[]};
  return base(url);
 });
 show();await screen.findByRole('heading',{name:'admin'});
 fireEvent.click(screen.getByRole('button',{name:/^Telegram ·/}));
 expect(await screen.findByRole('heading',{name:'System bot'})).toBeVisible();
 expect(screen.getByRole('button',{name:'Test and save'})).toBeVisible();
 // The dedicated Telegram administration screen uses separate bot profiles.
 fireEvent.click(screen.getByRole('button',{name:'Telegram'}));
 expect(await screen.findByRole('heading',{name:'Telegram workspace'})).toBeVisible();
 fireEvent.click(screen.getByRole('button',{name:'Bot connections'}));
 expect(screen.getByRole('heading',{name:'Administrator Bot'})).toBeVisible();
 expect(screen.getByRole('heading',{name:'Sterling User Bot'})).toBeVisible();
});


it('puts one shared GitHub setup in the administrator section',async()=>{
 const base=api.get.getMockImplementation()!;
 api.get.mockImplementation(async(url:string)=>url==='/api/v1/ops/github-connection'?{connected:false,configured:false,can_configure:true,access_allowed:true}:base(url));
 show();await screen.findByRole('heading',{name:'Member'});
 fireEvent.click(within(screen.getByRole('navigation',{name:'Administration sections'})).getByRole('button',{name:'GitHub'}));
 expect(await screen.findByLabelText('GitHub App client ID')).toBeVisible();
 expect(screen.getByLabelText('GitHub App private-key file (.pem)')).toBeVisible();
 expect(screen.getByRole('link',{name:'Register a GitHub App ↗'})).toBeVisible();
 expect(screen.queryByRole('combobox',{name:'Assigned Sterling user'})).toBeNull();
});

it('uses selected-user GitHub tab for viewing access, without per-user credentials',async()=>{
 show();await screen.findByRole('heading',{name:'Member'});
 fireEvent.click(within(screen.getByRole('navigation',{name:'User management'})).getByRole('button',{name:'GitHub'}));
 expect(await screen.findByRole('heading',{name:'Member · GitHub viewing access'})).toBeVisible();
 expect(screen.getByText(/No personal Client ID/)).toBeVisible();
 expect(screen.queryByLabelText('GitHub App client ID')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Open this user’s access settings'}));
 expect(await screen.findByRole('heading',{name:'Settings permissions'})).toBeVisible();
 expect(screen.queryByLabelText('Merge GitHub PRs')).toBeNull();
 expect(api.put).not.toHaveBeenCalled();
});

it('does not offer GitHub access changes for an inactive selected user',async()=>{
 const base=api.get.getMockImplementation()!;
 api.get.mockImplementation(async(url:string)=>url==='/api/v1/admin/directory'?{users:[{...member,active:false}],brokers:[]}:base(url));
 show();await screen.findByRole('heading',{name:'Member'});
 fireEvent.click(within(screen.getByRole('navigation',{name:'User management'})).getByRole('button',{name:'GitHub'}));
 expect(await screen.findByText(/This account is inactive/)).toBeVisible();
 expect(screen.queryByLabelText('GitHub App client ID')).toBeNull();
});

it('renders a semantic interactive authorization model without changing any grant',async()=>{
 show();
 await screen.findByRole('heading',{name:'Member'});
 expect(screen.getByRole('heading',{name:'One administrator. Three Sterling experiences.'})).toBeVisible();
 const toggle=screen.getByRole('button',{name:'Explore access layers'});
 expect(toggle).toHaveAttribute('aria-pressed','false');
 fireEvent.click(toggle);
 expect(screen.getByRole('button',{name:'Collapse layers'})).toHaveAttribute('aria-pressed','true');
 expect(api.patch).not.toHaveBeenCalled();
 expect(api.put).not.toHaveBeenCalled();
});
it('labels only server-certified tiers and filters by them',async()=>{
 const base=api.get.getMockImplementation()!;
 api.get.mockImplementation(async(url:string)=>url==='/api/v1/admin/directory'
  ?{users:[{...member,account_type:'sterling_basic',features:{kite:false,radio:true,tv:true}}],brokers:[]}
  :base(url));
 show();
 await screen.findByRole('heading',{name:'Member'});
 expect(screen.getAllByText('Sterling Basic').length).toBeGreaterThan(0);
 fireEvent.change(screen.getByRole('combobox',{name:'Account tier'}),{target:{value:'Sterling Pro+'}});
 expect(screen.getByText('No users match your search.')).toBeVisible();
 expect(api.put).not.toHaveBeenCalled();
});
it('offers initial account templates but does not send them until Save user',async()=>{
 show();
 fireEvent.click(await screen.findByRole('button',{name:'Add user'}));
 const tier=await screen.findByRole('button',{name:/Sterling Basic.*Apply template/});
 fireEvent.click(tier);
 expect(tier).toHaveAttribute('aria-pressed','true');
 expect(screen.getByRole('checkbox',{name:'Allow kite access'})).not.toBeChecked();
 expect(screen.getByRole('checkbox',{name:'Allow tv access'})).toBeChecked();
 expect(screen.getByRole('checkbox',{name:'Allow radio access'})).toBeChecked();
 expect(api.post).not.toHaveBeenCalled();
});


it('keeps an unsaved access draft when a tier shortcut is cancelled',async()=>{
 show();
 await screen.findByRole('heading',{name:'Member'});
 fireEvent.click(screen.getByRole('button',{name:'Access'}));
 fireEvent.click(await screen.findByRole('checkbox',{name:'Allow kite access'}));
 const tiers=screen.getByRole('region',{name:'Observed Sterling account tiers'});
 fireEvent.click(within(tiers).getByRole('button',{name:/Sterling Basic/}));
 const dialog=await screen.findByRole('alertdialog',{name:'Discard unsaved changes?'});
 fireEvent.click(within(dialog).getByRole('button',{name:'Cancel'}));
 expect(screen.getByRole('checkbox',{name:'Allow kite access'})).toBeChecked();
 expect(screen.getByRole('combobox',{name:'Account tier'})).toHaveValue('all');
 fireEvent.click(within(tiers).getByRole('button',{name:/Sterling Basic/}));
 fireEvent.click(within(await screen.findByRole('alertdialog')).getByRole('button',{name:'Discard'}));
 await waitFor(()=>expect(screen.queryByRole('checkbox',{name:'Allow kite access'})).toBeNull());
 expect(screen.getByRole('combobox',{name:'Account tier'})).toHaveValue('Sterling Basic');
 expect(within(tiers).getByRole('button',{name:/Sterling Basic/})).toHaveAttribute('aria-pressed','true');
 expect(api.put).not.toHaveBeenCalled();
});

it('shows only the selected Sterling user\'s brokers in their detail view',async()=>{
 const base=api.get.getMockImplementation()!;
 const own={id:'owned-kite',user_id:'member',label:'Member Kite',kite_user_id:'TEST_MEMBER',is_active:true,
  connected:false,has_credentials:true,updated_at_ms:10};
 const other={...own,id:'other-kite',user_id:'different-sterling-user',label:'Other User Kite',kite_user_id:'TEST_OTHER'};
 api.get.mockImplementation(async(url:string)=>{
   if(url==='/api/v1/admin/directory')return {users:[{...member,brokers:[own]}],brokers:[own,other]};
   if(url==='/api/v1/admin/brokers')return {brokers:[own,other],preferred_login_by_user:{}};
   if(url.includes('/login-credentials'))return {password_saved:false};
   return base(url);
 });
 show();
 await screen.findByRole('heading',{name:'Member'});
 fireEvent.click(screen.getByRole('button',{name:/^Brokers · 1/}));
 const section=await screen.findByRole('region',{name:'Broker connections for Member'});
 expect(within(section).getByRole('article',{name:'Broker connection Member Kite'})).toBeVisible();
 expect(within(section).queryByRole('article',{name:'Broker connection Other User Kite'})).toBeNull();
 expect(within(section).getByRole('button',{name:'Open Broker Accounts Studio'})).toBeVisible();
 expect(api.post).not.toHaveBeenCalled();
});

it('requires a danger confirmation before removing a regular user', async () => {
  api.post.mockResolvedValue({ok:true,archived:true});
  show();
  await screen.findByRole('heading',{name:'Member'});
  fireEvent.click(screen.getByRole('button',{name:'Remove user'}));
  expect(api.post).not.toHaveBeenCalled();
  const dialog=await screen.findByRole('alertdialog',{name:'Remove Member?'});
  fireEvent.click(within(dialog).getByRole('button',{name:'Cancel'}));
  expect(api.post).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:'Remove user'}));
  fireEvent.click(within(await screen.findByRole('alertdialog',{name:'Remove Member?'})).getByRole('button',{name:'Remove user'}));
  await waitFor(()=>expect(api.post).toHaveBeenCalledWith('/api/v1/auth/users/member/archive',{confirm_username:'Member'}));
  expect(await screen.findByText('User removed from directory. Audit history retained.')).toBeVisible();
});
