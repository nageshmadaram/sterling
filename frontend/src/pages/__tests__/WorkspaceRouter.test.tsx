import {useAppearance,DEFAULT_APPEARANCE} from '../../appearance/store';
import { cleanup, fireEvent, render, screen, act, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { setDraftDirty, resetDraftGuard } from '../../components/kite/config/unsavedDraftGuard';
import { WorkspaceRouter, type SessionPolicy } from '../WorkspaceRouter';
import { useStore } from '../../store/useStore';
const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock('../../utils/api', () => ({ api, hasPendingApiWrites: () => false }));
vi.mock('../KiteRuntime', () => ({ default: () => <div>Kite runtime mounted</div> }));
vi.mock('../MediaWorkspace', () => ({ default: ({ feature }: { feature: string }) => <div>{feature} runtime mounted</div> }));
vi.mock('../GitHubWorkspace',()=>({default:()=> <div>Independent GitHub workspace mounted</div>}));
vi.mock('../Administration', () => ({ default: () => <div>Central administration mounted</div> }));
vi.mock('../../components/auth/PreferenceGate', () => ({ PreferenceGate: ({ children }: { children: React.ReactNode }) => <>{children}</> }));
vi.mock('../../components/kite/ThemeToggle', () => ({ ThemeToggle: () => <button>Theme</button> }));
vi.mock('../../components/kite/ProfilePhotoCropper', () => ({ ProfilePhotoCropper: () => <div>Selected photo crop preserved</div> }));
const base: SessionPolicy = { user_id: 'member', username: 'Member', role: 'user', administrator: false, policy_revision: 0, features: { kite: false, tv: false, radio: false } };
beforeEach(() => {
  useStore.getState().setTheme('light');
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,interfaceMode:'classic',preset:'',startScreen:'overview',interfaceGuidelines:true});
  vi.resetAllMocks(); window.history.replaceState({}, '', '/'); vi.spyOn(window, 'scrollTo').mockImplementation(() => {});
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute('open'); };
  api.post.mockResolvedValue({ status: 'pending' });
});
afterEach(() => { cleanup(); resetDraftGuard(); vi.restoreAllMocks(); });
function show(policy: SessionPolicy) {
  api.get.mockResolvedValue(policy);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><WorkspaceRouter /></QueryClientProvider>); return client;
}
for (let mask = 0; mask < 8; mask++) it(`offers granted workspaces and access requests for combination ${mask}`, async () => {
  const policy = { ...base, features: { kite: !!(mask & 1), tv: !!(mask & 2), radio: !!(mask & 4) } }; show(policy);
  await screen.findByRole('heading', { name: 'Choose your workspace' });
  for (const [feature, name] of [['kite', 'Arc'], ['tv', 'Space'], ['radio', 'Echo']] as const) {
    if(feature==='kite' && !policy.features.kite){
      expect(screen.queryByRole('button',{name:'Request access to Arc'})).toBeNull();
    }else{
      expect(screen.getByRole(policy.features[feature] ? 'link' : 'button', { name: `${policy.features[feature] ? 'Open' : 'Request access to'} ${name}` })).toBeInTheDocument();
    }
  }
  expect(screen.queryByText(/runtime mounted/)).toBeNull();
});
it('revokes a mounted feature without sending a request until explicitly clicked', async () => {
  const policy = { ...base, features: { kite: false, tv: true, radio: false } }; const client = show(policy);
  fireEvent.click(await screen.findByRole('link', { name: /^(?:Open Space|Space Live television and your library)$/ })); await screen.findByText('tv runtime mounted');
  act(() => client.setQueryData(['sterling-session-policy'], { ...policy, features: base.features }));
  await screen.findByRole('heading', { name: 'Space is not enabled for your account' });
  expect(screen.queryByText('tv runtime mounted')).toBeNull();
  expect(api.post).not.toHaveBeenCalled();
  expect(screen.getByRole('navigation',{name:'Breadcrumb'}).querySelector('button')?.textContent?.trim()).toBe('Home');
  fireEvent.click(screen.getByRole('button', { name: 'Request access to Space' }));
  await waitFor(() => expect(api.post).toHaveBeenCalledTimes(1));
  expect(api.post).toHaveBeenCalledWith('/api/v1/settings/access-requests', { feature: 'tv' });
});

it('keeps KITE inaccessible and unnamed on direct navigation without an assignment', async () => {
  show({ ...base });
  await screen.findByRole('heading',{name:'Choose your workspace'});
  expect(screen.queryByText(/Markets, portfolios and trading/)).toBeNull();
  act(()=>window.dispatchEvent(new CustomEvent('sterling-navigate',{detail:'kite'})));
  expect(await screen.findByRole('heading', { name: 'Workspace unavailable' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Request access to Arc' })).toBeNull();
  expect(api.post).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('navigation',{name:'Breadcrumb'}).querySelector('button')!);
  expect(await screen.findByRole('heading', { name: 'Choose your workspace' })).toBeInTheDocument();
});

it('does not expose hidden Kite in the chooser, including direct URL requests', async () => {
  const visibility = {kite:false,radio:true,tv:true};
  const policy = {...base,features:{kite:false,radio:true,tv:true},visibility};
  show(policy);
  await screen.findByRole('heading',{name:'Choose your workspace'});
  expect(screen.queryByRole('button',{name:/Arc/})).toBeNull();
  expect(screen.getByRole('link',{name:/^(?:Open Echo|Echo Radio, music and live stations)$/})).toBeInTheDocument();
  expect(screen.getByRole('link',{name:/^(?:Open Space|Space Live television and your library)$/})).toBeInTheDocument();
  act(()=>window.dispatchEvent(new CustomEvent('sterling-navigate',{detail:'kite'})));
  await screen.findByRole('heading',{name:'Workspace unavailable'});
  expect(screen.queryByRole('button',{name:/Request access to Arc/})).toBeNull();
  expect(api.post).not.toHaveBeenCalled();
});

it('opens an explicit admin management link, with no empty-feature message', async () => {
  window.history.replaceState({}, '', '/administration');
  show({ ...base, role: 'admin', administrator: true }); await screen.findByText('Central administration mounted');
  expect(screen.queryByText('No features enabled')).toBeNull(); expect(screen.queryByText('Kite runtime mounted')).toBeNull();
});
it('keeps administrators landing in management on / with no entry chooser, whatever the start screen', async () => {
  for (const startScreen of ['chooser','overview'] as const) {
    cleanup(); window.history.replaceState({}, '', '/');
    useAppearance.getState().replace({...DEFAULT_APPEARANCE,startScreen,preset:'stellar',base:'light',interfaceGuidelines:true});
    useStore.getState().setTheme('light');
    show({...base,role:'admin',administrator:true,features:{kite:true,radio:true,tv:true}});
    await screen.findByText('Central administration mounted');
    expect(screen.queryByRole('dialog',{name:'Choose your workspace'})).toBeNull();
  }
});

it('makes Stellar Home reachable through the chooser even when mobile navigation is hidden',async()=>{
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,startScreen:'overview',preset:'stellar',base:'light',interfaceGuidelines:true});
  useStore.getState().setTheme('light');
  window.history.replaceState({}, '', '/administration');
  show({...base,role:'admin',administrator:true,features:{kite:true,radio:true,tv:true}});
  await screen.findByText('Central administration mounted');
  fireEvent.click(screen.getByRole('button',{name:'Choose workspace'}));
  expect(screen.getByRole('dialog',{name:'Choose your workspace'})).toBeInTheDocument();
  fireEvent.click(screen.getByRole('link',{name:/^Open workspace overview/}));
  expect(window.location.pathname).toBe('/hub');
  expect(await screen.findByRole('main',{name:'SterlingHQ workspace hub'})).toBeInTheDocument();
  expect(screen.queryByRole('dialog',{name:'Choose your workspace'})).toBeNull();
});

it('reopens the Stellar admin hub from a direct URL after a browser refresh',async()=>{
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,startScreen:'overview',preset:'stellar',base:'light',interfaceGuidelines:true});
  useStore.getState().setTheme('light');
  window.history.replaceState({},'', '/hub');
  show({...base,role:'admin',administrator:true});
  expect(await screen.findByRole('main',{name:'SterlingHQ workspace hub'})).toBeInTheDocument();
  expect(screen.queryByText('Central administration mounted')).toBeNull();
  expect(screen.queryByRole('navigation',{name:'Accessible workspaces'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Choose workspace'}));
  expect(within(screen.getByRole('dialog',{name:'Choose your workspace'})).getByRole('link',{name:/^Administration/})).toHaveAttribute('href','/administration');
});

it('uses an overlay to switch and removes the duplicate header in Kite', async () => {
  show({ ...base, features: { kite: true, tv: true, radio: true } });
  fireEvent.click(await screen.findByRole('link', { name: /^(?:Open Arc|Arc Markets, portfolios and trading)$/ })); await screen.findByText('Kite runtime mounted');
  expect(document.querySelector('.workspace-header')).toBeNull();
  act(() => window.dispatchEvent(new Event('sterling-select-workspace')));
  expect(screen.getByRole('dialog', { name: 'Choose your workspace' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('link', { name: /^(?:Open Echo|Echo Radio, music and live stations)$/ })); await screen.findByText('radio runtime mounted');
  expect(screen.queryByText('Kite runtime mounted')).toBeNull();
  expect(screen.queryByRole('dialog')).toBeNull();
  expect(screen.queryByRole('navigation', { name: 'Workspace navigation' })).toBeNull();
});
it('preserves a settings draft when selecting another UI is cancelled', async () => {
  show({ ...base, features: { kite: true, tv: true, radio: true } });
  fireEvent.click(await screen.findByRole('link', { name: /^(?:Open Arc|Arc Markets, portfolios and trading)$/ })); await screen.findByText('Kite runtime mounted');
  setDraftDirty('workspace-test', true); vi.spyOn(window, 'confirm').mockReturnValue(false);
  act(() => window.dispatchEvent(new Event('sterling-select-workspace')));
  fireEvent.click(screen.getByRole('link', { name: /^(?:Open Echo|Echo Radio, music and live stations)$/ }));
  expect(screen.getByText('Kite runtime mounted')).toBeInTheDocument(); expect(window.location.pathname).toBe('/kite');
});

it('preserves a selected photo and mounted workspace through a transient policy poll failure', async () => {
  const policy = { ...base, features: { kite: true, tv: true, radio: true } };
  const client = show(policy);
  fireEvent.click(await screen.findByRole('link', { name: /^(?:Open Arc|Arc Markets, portfolios and trading)$/ }));
  await screen.findByText('Kite runtime mounted');
  act(() => window.dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:'profile'}})));
  fireEvent.change(await screen.findByLabelText('Choose profile picture'), {
    target: { files: [new File(['synthetic photo'], 'portrait.png', { type: 'image/png' })] },
  });
  expect(await screen.findByRole('dialog', { name: 'Crop profile picture' })).toBeInTheDocument();
  api.get.mockRejectedValue(new Error('Connection interrupted'));
  await act(async () => { await client.refetchQueries({ queryKey: ['sterling-session-policy'] }); });
  expect(screen.getByText('Kite runtime mounted')).toBeInTheDocument();
  expect(screen.queryByText('Access could not be verified')).toBeNull();
  expect(screen.getByRole('dialog', { name: 'Crop profile picture' })).toHaveTextContent('Selected photo crop preserved');
  api.get.mockResolvedValue(policy);
  await act(async () => { await client.refetchQueries({ queryKey: ['sterling-session-policy'] }); });
  expect(await screen.findByText('Kite runtime mounted')).toBeInTheDocument();
  expect(screen.getByRole('dialog', { name: 'Crop profile picture' })).toBeInTheDocument();
});

it('shows a passive Space label after switching from Kite or Echo, never a Space button', async () => {
  show({ ...base, features: { kite: true, tv: true, radio: true } });
  fireEvent.click(await screen.findByRole('link', { name: /^(?:Open Arc|Arc Markets, portfolios and trading)$/ }));
  await screen.findByText('Kite runtime mounted');
  act(() => window.dispatchEvent(new Event('sterling-select-workspace')));
  fireEvent.click(screen.getByRole('link', { name: /^(?:Open Space|Space Live television and your library)$/ }));
  await screen.findByText('tv runtime mounted');
  expect(screen.getByTestId('workspace-active-name')).toHaveTextContent('Space');
  expect(screen.queryByRole('button', { name: 'Switch workspace from Space' })).toBeNull();
  expect(document.querySelector('.workspace-cycle')).toBeNull();

  // Switch back to Echo through the explicit chooser, then enter Space again.
  fireEvent.click(screen.getByRole('button', { name: 'Choose workspace' }));
  fireEvent.click(screen.getByRole('link', { name: /^(?:Open Echo|Echo Radio, music and live stations)$/ }));
  await screen.findByText('radio runtime mounted');
  expect(screen.getByTestId('workspace-active-name')).toHaveTextContent('Echo');
  expect(screen.queryByRole('button', { name: 'Switch workspace from Echo' })).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Choose workspace' }));
  fireEvent.click(screen.getByRole('link', { name: /^(?:Open Space|Space Live television and your library)$/ }));
  await screen.findByText('tv runtime mounted');
  expect(screen.getByTestId('workspace-active-name')).toHaveTextContent('Space');
  expect(screen.queryByRole('button', { name: 'Switch workspace from Space' })).toBeNull();
  expect(window.location.pathname).toBe('/tv');
});

it('cycles Echo and Space only through permitted destinations while retaining the header', async () => {
  show({ ...base, features: { kite: false, tv: true, radio: true } });
  fireEvent.click(await screen.findByRole('link',{name:/^(?:Open Echo|Echo Radio, music and live stations)$/}));
  await screen.findByText('radio runtime mounted');
  act(() => window.dispatchEvent(new Event('sterling-cycle-workspace')));
  await screen.findByText('tv runtime mounted');
  expect(window.location.pathname).toBe('/tv');
  expect(screen.queryByRole('button',{name:'Minimize media header'})).toBeNull();
  act(() => window.dispatchEvent(new Event('sterling-cycle-workspace')));
  await screen.findByText('radio runtime mounted');
  expect(window.location.pathname).toBe('/radio');
});

it('Android Back from Echo stays in Radio rather than reopening previously visited Space',async()=>{
  vi.stubGlobal('innerWidth',390);
  show({...base,features:{kite:false,tv:true,radio:true}});
  fireEvent.click(await screen.findByRole('link',{name:/^(?:Open Space|Space Live television and your library)$/}));
  await screen.findByText('tv runtime mounted');
  act(() => window.dispatchEvent(new Event('sterling-cycle-workspace')));
  await screen.findByText('radio runtime mounted');
  expect(window.location.pathname).toBe('/radio');
  act(()=>{
    window.history.replaceState({},'','/tv');
    fireEvent.popState(window);
  });
  expect(window.location.pathname).toBe('/radio');
  expect(screen.getByText('radio runtime mounted')).toBeInTheDocument();
  expect(screen.getByText('tv runtime mounted').closest('[inert]')).not.toBeNull();
  vi.unstubAllGlobals();
});

it('phone Back from Space after visiting Echo stays in TV',async()=>{
  vi.stubGlobal('innerWidth',390);
  vi.stubGlobal('matchMedia',vi.fn(()=>({matches:true,addEventListener(){},removeEventListener(){}})));
  show({...base,features:{kite:false,tv:true,radio:true}});
  fireEvent.click(await screen.findByRole('link',{name:/^(?:Open Echo|Echo Radio, music and live stations)$/}));
  await screen.findByText('radio runtime mounted');
  act(() => window.dispatchEvent(new Event('sterling-cycle-workspace')));
  await screen.findByText('tv runtime mounted');
  expect(window.location.pathname).toBe('/tv');
  const back=vi.fn();
  window.addEventListener('sterling-tv-command',back);
  act(()=>{
    window.history.replaceState({sterlingMediaBoundary:'radio:old'},'','/radio');
    fireEvent.popState(window);
  });
  expect(window.location.pathname).toBe('/tv');
  expect(screen.getByText('tv runtime mounted')).toBeInTheDocument();
  expect(screen.queryByText('radio runtime mounted')).toBeNull();
  expect(back).toHaveBeenCalledTimes(1);
  expect((back.mock.calls[0][0] as CustomEvent).detail).toEqual({action:'back'});
  window.removeEventListener('sterling-tv-command',back);
  vi.unstubAllGlobals();
});

it('TV inner navigation closes one layer without routing back to Echo',async()=>{
  vi.stubGlobal('innerWidth',390);
  show({...base,features:{kite:false,tv:true,radio:true}});
  fireEvent.click(await screen.findByRole('link',{name:/^(?:Open Space|Space Live television and your library)$/}));
  await screen.findByText('tv runtime mounted');
  const command=vi.fn();window.addEventListener('sterling-tv-command',command);
  act(()=>window.dispatchEvent(new CustomEvent('sterling-tv-nav',{detail:1})));
  const marker=window.history.state.sterlingMediaBoundary;
  expect(marker).toMatch(/^tv:/);
  act(()=>{
    window.history.replaceState({sterlingMediaBoundary:marker},'','/tv');
    fireEvent.popState(window);
  });
  expect(command).toHaveBeenCalledTimes(1);
  expect(window.location.pathname).toBe('/tv');
  expect(screen.getByText('tv runtime mounted')).toBeInTheDocument();
  window.removeEventListener('sterling-tv-command',command);
  vi.unstubAllGlobals();
});





it('lets an Echo inner view consume Back before crossing the workspace boundary',async()=>{
  vi.stubGlobal('innerWidth',390);
  show({...base,features:{kite:false,tv:true,radio:true}});
  fireEvent.click(await screen.findByRole('link',{name:/^(?:Open Echo|Echo Radio, music and live stations)$/}));
  await screen.findByText('radio runtime mounted');
  const back=vi.fn();
  window.addEventListener('sterling-radio-command',back);
  act(()=>window.dispatchEvent(new CustomEvent('sterling-radio-nav',{detail:1})));
  const marker=window.history.state.sterlingMediaBoundary;
  expect(marker).toMatch(/^radio:/);
  act(()=>{
    // Returning from an in-Echo layer still carries the Echo root marker.
    window.history.replaceState({sterlingMediaBoundary:marker},'','/radio');
    fireEvent.popState(window);
  });
  expect(back).toHaveBeenCalledTimes(1);
  expect(window.location.pathname).toBe('/radio');
  expect(screen.getByText('radio runtime mounted')).toBeInTheDocument();
  window.removeEventListener('sterling-radio-command',back);
  vi.unstubAllGlobals();
});

it.each([401,403])('closes the workspace immediately on authoritative denial %s',async status=>{
 const client=show({...base,features:{kite:true,tv:true,radio:true}});
 fireEvent.click(await screen.findByRole('link',{name:/^(?:Open Echo|Echo Radio, music and live stations)$/}));await screen.findByText('radio runtime mounted');
 api.get.mockRejectedValue(Object.assign(new Error('Access denied'),{status}));
 await act(async()=>{await client.refetchQueries({queryKey:['sterling-session-policy']});});
 // A failed background refetch may retain cached data; authoritative denial
 // must still be visible to the policy observer and remove workspace media.
 await waitFor(()=>expect(client.getQueryState(['sterling-session-policy'])?.error).toMatchObject({status}));
 await waitFor(()=>expect(screen.queryByText('radio runtime mounted')).toBeNull());
 expect(screen.getByText('Access could not be verified')).toBeInTheDocument();
});

it('keeps native workspace links for modified clicks without routing the current page', async () => {
  show({...base,features:{kite:true,tv:true,radio:true}});
  const link=await screen.findByRole('link',{name:/^(?:Open Arc|Arc Markets, portfolios and trading)$/});
  expect(link).toHaveAttribute('href','/kite');
  fireEvent.click(link,{ctrlKey:true});
  expect(window.location.pathname).toBe('/');
  expect(screen.queryByText('Kite runtime mounted')).toBeNull();
});


it('renders the structurally redesigned Stellar hub with permission-filtered navigation', async () => {
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,startScreen:'overview',preset:'stellar',base:'light',interfaceGuidelines:true});
  useStore.getState().setTheme('light');
  const policy={...base,features:{kite:false,radio:true,tv:true},visibility:{kite:false,radio:true,tv:true}};
  show(policy);
  await screen.findByRole('heading',{name:/Welcome/});
  expect(document.querySelector('.st-hub')).not.toBeNull();
  expect(screen.getByRole('heading',{name:/Welcome/})).toBeInTheDocument();
  expect(document.querySelector('.st-hub-summary')).toBeNull();
  // Only rendered cards should occupy CSS grid tracks; hidden Kite must not
  // leave a phantom bento card or blank lower row.
  expect(document.querySelectorAll('.st-hub-grid>.st-card')).toHaveLength(2);
  expect(document.querySelector('.st-hub-grid .st-workspace-art-kite')).toBeNull();
  expect(screen.queryByRole('button',{name:/Request access to Arc/})).toBeNull();
  expect(screen.queryByRole('navigation',{name:'Accessible workspaces'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Open Space'}));
  await screen.findByText('tv runtime mounted');
  expect(screen.getByTestId('workspace-active-name')).toHaveTextContent('Space');
  fireEvent.click(screen.getByRole('button',{name:'Choose workspace'}));
  const chooser=within(screen.getByRole('dialog',{name:'Choose your workspace'}));
  expect(chooser.queryByRole('link',{name:/^(?:Open Arc|Arc Markets, portfolios and trading)$/})).toBeNull();
  expect(chooser.getByRole('link',{name:/^(?:Open Echo|Echo Radio, music and live stations)$/})).toBeInTheDocument();
  expect(chooser.getByRole('link',{name:/^(?:Open Space|Space Live television and your library)$/})).toBeInTheDocument();
  expect(api.post).not.toHaveBeenCalled();
  useStore.getState().setTheme('dark');
});

it('mounts the independent Stellar shell and its one authorized KITE sidebar', async () => {
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,startScreen:'overview',preset:'stellar',base:'light',interfaceGuidelines:true});
  useStore.getState().setTheme('light');
  show({...base,features:{kite:true,radio:true,tv:false}});
  fireEvent.click(await screen.findByRole('button',{name:'Open Arc'}));
  await screen.findByText('Kite runtime mounted');
  expect(document.querySelector('.workspace-header')).toBeNull();
  expect(document.querySelector('.stellar-app')).not.toBeNull();
  expect(document.querySelector('.workspace-shell')).toBeNull();
  const sidebar=screen.getByRole('complementary',{name:'SterlingHQ navigation'});
  const navigation=screen.getByRole('navigation',{name:'Arc modules'});
  expect(sidebar).toContainElement(navigation);
  expect(screen.getByTestId('stellar-app-shell')).toHaveAttribute('data-workspace','kite');
  expect(screen.queryByRole('navigation',{name:'Accessible workspaces'})).toBeNull();
  expect(document.querySelector('.stellar-header-navigation')).toBeNull();
});

it('switches to Classic without changing the selected theme', async () => {
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,startScreen:'overview',preset:'stellar',base:'light',interfaceGuidelines:true});
  useStore.getState().setTheme('light');
  show({...base,features:{kite:true,radio:true,tv:true}});
  await screen.findByTestId('stellar-app-shell');
  expect(document.querySelector('.stellar-app')).not.toBeNull();
  expect(document.querySelector('.workspace-shell')).toBeNull();
  act(()=>useAppearance.getState().update({interfaceMode:'classic'}));
  await waitFor(()=>expect(screen.queryByTestId('stellar-app-shell')).toBeNull());
  expect(useAppearance.getState().settings.preset).toBe('stellar');
  expect(document.querySelector('.workspace-shell')).not.toHaveClass('stellar-has-rail');
});

it('uses the Classic Home composition independently of the selected theme', async () => {
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,interfaceMode:'classic',startScreen:'overview',preset:'stellar',base:'light',interfaceGuidelines:true});
  useStore.getState().setTheme('light');
  show({...base,features:{kite:true,radio:true,tv:true}});
  await screen.findByRole('heading',{name:'Choose your workspace'});
  expect(document.querySelector('.stellar-home-layout')).toBeNull();
  expect(document.querySelector('.workspace-launcher')).not.toBeNull();
  expect(screen.queryByRole('navigation',{name:'Accessible workspaces'})).toBeNull();
});

it('keeps the New interface when the colour theme changes', async () => {
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,interfaceMode:'new',startScreen:'overview',preset:'',base:'light',interfaceGuidelines:true});
  useStore.getState().setTheme('light');
  show({...base,features:{kite:true,radio:true,tv:true}});
  await screen.findByTestId('stellar-app-shell');
  act(()=>useAppearance.getState().update({preset:'meridian',base:'light'}));
  expect(screen.getByTestId('stellar-app-shell')).toBeInTheDocument();
  expect(useAppearance.getState().settings).toMatchObject({interfaceMode:'new',preset:'meridian'});
});

it('collapses Stellar navigation for a zero-grant account without hiding access requests', async () => {
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,startScreen:'overview',preset:'stellar',base:'light',interfaceGuidelines:true});
  useStore.getState().setTheme('light');
  show({...base,features:{kite:false,radio:false,tv:false}});
  await screen.findByRole('heading',{name:'No workspaces assigned'});
  expect(screen.queryByRole('navigation',{name:'Arc modules'})).toBeNull();
  expect(document.querySelector('.workspace-header.has-stellar-nav')).toBeNull();
  expect(document.querySelector('.st-hub-summary')).toBeNull();
  expect(screen.queryByRole('button',{name:'Request access to Arc'})).toBeNull();
  expect(api.post).not.toHaveBeenCalled();
});


it('refuses granted-but-hidden direct workspace URLs until visibility is restored', async () => {
  useAppearance.getState().replace({
    ...DEFAULT_APPEARANCE,startScreen:'overview',preset:'stellar',base:'light',interfaceGuidelines:true,
  });
  useStore.getState().setTheme('light');
  const restricted = {
    ...base,
    features: {kite:true,radio:true,tv:true},
    visibility: {kite:true,radio:true,tv:false},
  };
  window.history.replaceState({}, '', '/tv');
  const client=show(restricted);
  await screen.findByRole('heading',{name:'Workspace unavailable'});
  expect(screen.queryByText('tv runtime mounted')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Choose workspace'}));
  const chooser=within(screen.getByRole('dialog',{name:'Choose your workspace'}));
  expect(chooser.queryByRole('link',{name:/^(?:Open Space|Space Live television and your library)$/})).toBeNull();
  expect(chooser.getByRole('link',{name:/^(?:Open Echo|Echo Radio, music and live stations)$/})).toBeInTheDocument();
  fireEvent.click(chooser.getByRole('button',{name:'Close workspace selector'}));
  expect(api.post).not.toHaveBeenCalled();

  act(()=>client.setQueryData(['sterling-session-policy'],{
    ...restricted,visibility:{kite:true,radio:true,tv:true},
  }));
  await screen.findByText('tv runtime mounted');
  fireEvent.click(screen.getByRole('button',{name:'Choose workspace'}));
  expect(within(screen.getByRole('dialog',{name:'Choose your workspace'})).getByRole('link',{name:/^(?:Open Space|Space Live television and your library)$/})).toBeInTheDocument();
  expect(api.post).not.toHaveBeenCalled();
});
it('mounts GitHub independently of Kite and removes it when viewing is revoked',async()=>{
 window.history.replaceState({},'','/github');
 const policy={...base,features:{kite:false,radio:true,tv:true}};
 const caps={user_id:'member',administrator:false,active:true,revision:1,sections:{brokers:{visible:false,grants:[]},telegram:{visible:false,grants:[]},integrations:{visible:true,grants:[]}}};
 api.get.mockImplementation(async(path:string)=>path==='/api/v1/auth/me'?policy:path==='/api/v1/settings/capabilities'?caps:{});
 const client=new QueryClient({defaultOptions:{queries:{retry:false}}});render(<QueryClientProvider client={client}><WorkspaceRouter/></QueryClientProvider>);
 await screen.findByText('Independent GitHub workspace mounted');expect(screen.queryByText('Kite runtime mounted')).toBeNull();
 act(()=>client.setQueryData(['sterling-configuration-capabilities'],{...caps,sections:{...caps.sections,integrations:{visible:false,grants:[]}}}));
 await screen.findByRole('heading',{name:'Releases access required'});expect(screen.queryByText('Independent GitHub workspace mounted')).toBeNull();
});
it('does not reuse a different account’s cached GitHub capability',async()=>{
 window.history.replaceState({},'','/github');
 api.get.mockImplementation(async(path:string)=>path==='/api/v1/auth/me'?base:{user_id:'other',active:true,administrator:true,sections:{integrations:{visible:true,grants:[]}}});
 const client=new QueryClient({defaultOptions:{queries:{retry:false}}});render(<QueryClientProvider client={client}><WorkspaceRouter/></QueryClientProvider>);
 await screen.findByRole('heading',{name:'Releases access required'});expect(screen.queryByText('Independent GitHub workspace mounted')).toBeNull();
});

for (const administrator of [false]) it(`defaults to the compact entry chooser for ${administrator ? 'administrators' : 'members'}`, async () => {
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,interfaceMode:'classic',preset:'',interfaceGuidelines:true});
  show({...base,administrator,features:{kite:false,radio:true,tv:true},visibility:{kite:false,radio:true,tv:true}});
  const dialog=within(await screen.findByRole('dialog',{name:'Choose your workspace'}));
  expect(dialog.queryByRole('button',{name:/Arc/})).toBeNull();
  expect(dialog.getByRole('link',{name:'Open Echo'})).toHaveAttribute('href','/radio');
  expect(document.querySelector('dialog .st-workspace-model')).toBeNull();
  expect(screen.queryByText('Central administration mounted')).toBeNull();
  fireEvent.click(dialog.getByRole('link',{name:'Open Echo'}));
  await screen.findByText('radio runtime mounted');
  expect(screen.queryByRole('dialog',{name:'Choose your workspace'})).toBeNull();
  expect(api.post).not.toHaveBeenCalled();
});
it('skips the entry chooser in Meridian, whose home is already the workspace list', async () => {
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:'meridian',base:'light',interfaceGuidelines:true});
  useStore.getState().setTheme('light');
  show({...base,features:{kite:true,radio:true,tv:true}});
  await waitFor(()=>expect(screen.queryByText(/Access could not be verified/)).toBeNull());
  await new Promise(r=>setTimeout(r,50));
  expect(screen.queryByRole('dialog',{name:'Choose your workspace'})).toBeNull();
});
it('dismisses an explicitly configured entry chooser to the overview and allows reopening',async()=>{
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,interfaceMode:'classic',preset:'',startScreen:'chooser',interfaceGuidelines:true});
  show({...base,features:{kite:true,radio:true,tv:true}});
  const dialog=await screen.findByRole('dialog',{name:'Choose your workspace'});
  fireEvent.click(within(dialog).getByRole('button',{name:'Close workspace selector'}));
  expect(screen.queryByRole('dialog',{name:'Choose your workspace'})).toBeNull();
  expect(document.querySelectorAll('.workspace-launcher .st-workspace-model')).toHaveLength(3);
  fireEvent.click(screen.getByRole('button',{name:'Choose workspace'}));
  expect(screen.getByRole('dialog',{name:'Choose your workspace'})).toBeInTheDocument();
});
for(const path of ['/radio','/hub','/administration','/?account=appearance']) it(`preserves direct ${path} links with the default entry preference`,async()=>{
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,interfaceMode:'classic',preset:'',interfaceGuidelines:true});
  window.history.replaceState({},'',path);
  show({...base,administrator:true,features:{kite:true,radio:true,tv:true}});
  await screen.findByRole('button',{name:'Choose workspace'});
  expect(screen.queryByRole('dialog',{name:'Choose your workspace'})).toBeNull();
  expect(window.location.pathname + window.location.search).toBe(path);
});

it('recovers a timed-out access check without trusting unverified cached permissions',async()=>{
  window.history.replaceState({},'','/kite');
  let online=false;
  api.get.mockImplementation((path:string)=>path==='/api/v1/auth/me'
    ? online ? Promise.resolve({...base,features:{...base.features,kite:true}})
      : Promise.reject(Object.assign(new Error('signal is aborted without reason'),{name:'AbortError',code:'READ_TIMEOUT',status:408}))
    : Promise.resolve({user_id:'member',active:false,sections:{}}));
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={client}><WorkspaceRouter/></QueryClientProvider>);
  expect(await screen.findByRole('heading',{name:'Reconnecting to SterlingHQ'},{timeout:4500})).toBeInTheDocument();
  expect(screen.queryByText('Kite runtime mounted')).toBeNull();
  expect(screen.queryByText('signal is aborted without reason')).toBeNull();
  online=true;fireEvent.click(screen.getByRole('button',{name:'Retry'}));
  expect(await screen.findByText('Kite runtime mounted')).toBeInTheDocument();
});

it('makes the current workspace a visible, keyboard-operable selector and keeps KITE absent for media-only members',async()=>{
 useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:'stellar',base:'light',startScreen:'overview',interfaceGuidelines:true});
 useStore.getState().setTheme('light');
 show({...base,features:{kite:false,radio:true,tv:true}});
 const current=await screen.findByRole('button',{name:/Current workspace:.*Choose workspace/i});
 expect(current).toBeVisible();
 expect(current.querySelector('[data-testid="workspace-active-name"]')).not.toBeNull();
 fireEvent.click(current);
 const dialog=await screen.findByRole('dialog',{name:'Choose your workspace'});
 expect(within(dialog).queryByText(/Arc|trading|market research/i)).toBeNull();
 expect(within(dialog).getByRole('link',{name:/Open Echo/})).toBeVisible();
 expect(screen.getByRole('contentinfo',{name:'SterlingHQ information and navigation'})).toBeInTheDocument();
 expect(screen.queryByRole('button',{name:'Arc workspace'})).toBeNull();
});

it('does not expose a KITE browser title or KITE-only theme on a direct unassigned route', async()=>{
 useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:'stellar',base:'light',interfaceGuidelines:true,startScreen:'overview'});
 useStore.getState().setTheme('light');
 window.history.replaceState({},'','/kite');
 show({...base,features:{kite:false,radio:true,tv:true}});
 expect(await screen.findByRole('heading',{name:'Workspace unavailable'})).toBeInTheDocument();
 expect(document.title).not.toMatch(/Arc/i);
 expect(screen.queryByText('Arc workspace')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Menu'}));
 expect(screen.queryByRole('button',{name:'Europe'})).toBeNull();
});

it('hides financial document title when a formerly assigned KITE workspace is revoked',async()=>{
 useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:'stellar',base:'light',interfaceGuidelines:true,startScreen:'overview'});
 useStore.getState().setTheme('light');
 window.history.replaceState({},'','/kite');
 const policy={...base,features:{kite:true,radio:true,tv:true}};
 const client=show(policy);
 await screen.findByText('Kite runtime mounted');
 expect(document.title).toMatch(/Arc/i);
 act(()=>client.setQueryData(['sterling-session-policy'],{...policy,features:{kite:false,radio:true,tv:true}}));
 expect(await screen.findByRole('heading',{name:'Workspace unavailable'})).toBeInTheDocument();
 expect(document.title).toBe('SterlingHQ');
});

it('never persists an unassigned KITE deep link as the current workspace',async()=>{
 localStorage.removeItem('sterling_current_workspace');
 useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:'stellar',base:'light',interfaceGuidelines:true,startScreen:'overview'});
 useStore.getState().setTheme('light');
 window.history.replaceState({},'','/kite');
 show({...base,features:{kite:false,radio:true,tv:true}});
 await screen.findByRole('heading',{name:'Workspace unavailable'});
 expect(localStorage.getItem('sterling_current_workspace')).not.toBe('kite');
});

it('fresh admin login opens chooser instead of a denied previous Kite workspace', async () => {
  window.history.replaceState({sterlingFreshLoginChooser:true}, '', '/hub');
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,startScreen:'overview',preset:'stellar',base:'light',interfaceGuidelines:true});
  useStore.getState().setTheme('light');
  show({...base,role:'admin',administrator:true,features:{kite:false,radio:false,tv:false}});
  const chooser=await screen.findByRole('dialog',{name:'Choose your workspace'});
  expect(within(chooser).getByRole('link',{name:/^Administration/})).toBeInTheDocument();
  expect(screen.queryByRole('heading',{name:'Workspace unavailable'})).toBeNull();
  fireEvent.click(within(chooser).getByRole('link',{name:/^Administration/}));
  await screen.findByText('Central administration mounted');
  expect(window.location.pathname).toBe('/administration');
  expect(window.history.state?.sterlingFreshLoginChooser).not.toBe(true);
  expect(screen.queryByRole('dialog',{name:'Choose your workspace'})).toBeNull();
});

it('fresh admin chooser is mandatory even with Meridian/overview preferences',async()=>{
  window.history.replaceState({sterlingFreshLoginChooser:true}, '', '/hub');
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,startScreen:'overview',preset:'meridian',base:'light',interfaceGuidelines:true});
  useStore.getState().setTheme('light');
  show({...base,role:'admin',administrator:true,features:{kite:false,radio:false,tv:false}});
  const chooser=await screen.findByRole('dialog',{name:'Choose your workspace'});
  fireEvent.click(within(chooser).getByRole('button',{name:'Close workspace selector'}));
  expect(window.history.state?.sterlingFreshLoginChooser).not.toBe(true);
  expect(screen.queryByRole('dialog',{name:'Choose your workspace'})).toBeNull();
});


for(const [route,label,other] of [['tv','Space','Echo'],['radio','Echo','Space']] as const){
  it(`uses Arc's top-left navigation trigger in ${label} and exposes only permitted workspaces`,async()=>{
    window.history.replaceState({},'',`/${route}`);
    show({...base,features:{kite:false,tv:true,radio:true}});
    await screen.findByText(`${route} runtime mounted`);
    const header=document.querySelector('.workspace-header')!;
    const trigger=within(header as HTMLElement).getByRole('button',{name:'Open navigation'});
    expect(header.firstElementChild).toBe(trigger);
    expect(trigger.querySelector('.sg-glyph--nav-breadcrumb')).not.toBeNull();
    expect(screen.getByTestId('workspace-active-name')).toHaveTextContent(label);
    fireEvent.click(trigger);
    const dialog=screen.getByRole('dialog',{name:'Workspace navigation'});
    expect(within(dialog).getByRole('button',{name:label})).toHaveAttribute('aria-current','page');
    expect(within(dialog).queryByRole('button',{name:'Arc'})).toBeNull();
    expect(within(dialog).queryByRole('button',{name:'Administration'})).toBeNull();
    fireEvent.click(within(dialog).getByRole('button',{name:other}));
    await screen.findByText(`${route==='tv'?'radio':'tv'} runtime mounted`);
    expect(screen.queryByRole('dialog',{name:'Workspace navigation'})).toBeNull();
  });
}

 it('persists applied Studio UI version and palette across WorkspaceRouter reload without cross-user leakage',async()=>{
 const {useEditionStore,storageKey}=await import('../../studio/editionStore');
 const {applyEdition}=await import('../../studio/editionTransition');
 const {usePreferenceSync}=await import('../../appearance/preferences');
 const previousSync=usePreferenceSync.getState();
 try{
  localStorage.clear();
  usePreferenceSync.setState({state:'saved',error:''});
  useEditionStore.getState().clear();
  window.history.replaceState({},'','/kite');
  const policy:SessionPolicy={...base,user_id:'member:1',tenant_id:'live',features:{kite:true,tv:false,radio:false}};
  show(policy);
  await screen.findByText('Kite runtime mounted');
  expect(useEditionStore.getState().identity).toEqual({user:'member:1',tenant:'live'});
  const key=storageKey({user:'member:1',tenant:'live'})!;
  expect(key).toBe('sterling.ui.edition.v1:live:member%3A1');
  let result='';
  act(()=>{result=applyEdition({...useEditionStore.getState().pref,edition:'studio',tone:'dark',density:'compact'});});
  expect(result).toBe('applied');
  expect(useEditionStore.getState().notice).toBe('Studio applied');
  expect(JSON.parse(localStorage.getItem(key)||'null')).toMatchObject({edition:'studio',tone:'dark',density:'compact'});

  // Simulate full browser reload with empty in-memory Zustand state:
  cleanup();
  useEditionStore.getState().clear();
  expect(useEditionStore.getState().pref.edition).toBe('current');
  window.history.replaceState({},'','/kite');
  show(policy);
  await screen.findByText('Kite runtime mounted');
  expect(useEditionStore.getState().pref).toMatchObject({edition:'studio',tone:'dark',density:'compact'});

  // Another user on the same browser stays isolated on Current:
  cleanup();
  useEditionStore.getState().clear();
  window.history.replaceState({},'','/kite');
  show({...policy,user_id:'other:2'});
  await screen.findByText('Kite runtime mounted');
  expect(useEditionStore.getState().pref.edition).toBe('current');
 }finally{
  useEditionStore.getState().clear();
  usePreferenceSync.setState(previousSync);
  localStorage.clear();
 }
});
