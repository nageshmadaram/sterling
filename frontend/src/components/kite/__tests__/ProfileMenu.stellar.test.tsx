import {QueryClient, QueryClientProvider} from '@tanstack/react-query';
import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest';
import {act, cleanup, fireEvent, render, screen, waitFor} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {ProfileMenu} from '../ProfileMenu';
import {signOutThisBrowser} from '../../../utils/signOut';
import {api} from '../../../utils/api';
import {useAppearance, DEFAULT_APPEARANCE} from '../../../appearance/store';
import {useStore} from '../../../store/useStore';

const profile = {username:'operator', display_name:'Operator', photo:'', role:'operator', user_id:'1'};
vi.mock('../../../utils/api', () => ({api:{get:vi.fn(), patch:vi.fn(), post:vi.fn()}}));
vi.mock('../../../hooks/useMobileBackLayer', () => ({useMobileBackLayer:() => {}}));
vi.mock('../PushSettings', () => ({disconnectPushDevice:vi.fn()}));
vi.mock('../../../utils/signOut', () => ({signOutThisBrowser:vi.fn()}));
vi.mock('../../icons8/Icons8ProfileSection', () => ({Icons8ProfileSection:() => <p>Icon options</p>}));

beforeEach(() => {
  vi.mocked(api.get).mockResolvedValue(profile);
  vi.mocked(api.patch).mockReset();
  vi.mocked(signOutThisBrowser).mockReset();
  useAppearance.setState({settings:{...DEFAULT_APPEARANCE, preset:'stellar'}});
  useStore.setState({theme:'light'});
  window.history.replaceState({workspace:'keep'}, '', '/kite?filter=open#watchlist');
  vi.stubGlobal('matchMedia', vi.fn(() => ({matches:false, addEventListener:vi.fn(), removeEventListener:vi.fn()})));
});
afterEach(() => {
  cleanup(); vi.unstubAllGlobals();
  useAppearance.setState({settings:{...DEFAULT_APPEARANCE,preset:''}});
  window.history.replaceState({}, '', '/');
});
async function mount(open = true) {
  const client = new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={client}><ProfileMenu/></QueryClientProvider>);
  if (open) {
    fireEvent.click(screen.getByRole('button', {name:'SterlingHQ account profile'}));
    fireEvent.click(screen.getByRole('button',{name:'My profile'}));
  }
  await waitFor(() => expect(screen.getByLabelText('Profile display name')).toHaveValue('Operator'));
}

it('returns to an external navigation opener instead of forcing the account avatar',async()=>{
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={client}><div className="workspace-shell">
    <button onClick={()=>window.dispatchEvent(new Event('sterling-open-profile'))}>Open account from navigation</button>
    <button className="account-menu-trigger">Account avatar</button>
    <ProfileMenu hiddenTrigger/>
  </div></QueryClientProvider>);
  const opener=screen.getByRole('button',{name:'Open account from navigation'});
  opener.focus();fireEvent.click(opener);
  fireEvent.click(screen.getByRole('button',{name:'My profile'}));
  await waitFor(()=>expect(screen.getByLabelText('Profile display name')).toHaveValue('Operator'));
  fireEvent.click(screen.getByRole('button',{name:'Close profile'}));
  expect(opener).toHaveFocus();
});

it('falls back to the account control when the original navigation opener becomes hidden',async()=>{
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={client}><div className="workspace-shell">
    <button onClick={()=>window.dispatchEvent(new Event('sterling-open-profile'))}>Temporary opener</button>
    <button className="account-menu-trigger">Account avatar</button>
    <ProfileMenu hiddenTrigger/>
  </div></QueryClientProvider>);
  const opener=screen.getByRole('button',{name:'Temporary opener'});
  opener.focus();fireEvent.click(opener);
  fireEvent.click(screen.getByRole('button',{name:'My profile'}));
  await waitFor(()=>expect(screen.getByLabelText('Profile display name')).toHaveValue('Operator'));
  opener.style.display='none';
  fireEvent.click(screen.getByRole('button',{name:'Close profile'}));
  expect(screen.getByRole('button',{name:'Account avatar'})).toHaveFocus();
});

describe('Stellar account completion', () => {
  it('offers a simple Sign out in Account overview without revoking other devices',async()=>{
    const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
    // Hold the sign-out promise to verify busy state without attempting a
    // jsdom page reload. The real function clears this browser's credentials.
    vi.mocked(signOutThisBrowser).mockImplementation(()=>new Promise<void>(()=>{}));
    render(<QueryClientProvider client={client}><ProfileMenu/></QueryClientProvider>);
    fireEvent.click(screen.getByRole('button',{name:'SterlingHQ account profile'}));
    expect(await screen.findByRole('region',{name:'SterlingHQ account overview'})).toBeInTheDocument();
    const signOut=screen.getByRole('button',{name:'Sign out',exact:true});
    expect(signOut.querySelector('.sg-glyph--logout')).not.toBeNull();
    fireEvent.click(signOut);
    await waitFor(()=>expect(signOutThisBrowser).toHaveBeenCalledOnce());
    expect(signOut).toBeDisabled();
    expect(vi.mocked(api.post).mock.calls.some(([url])=>url==='/api/v1/auth/profile/revoke-sessions')).toBe(false);
  });

  it('shows save state, requires a change, and supports discarding without a request', async () => {
    await mount();
    expect(screen.getByRole('heading', {name:'Your profile'})).toBeVisible();
    expect(screen.getByRole('button', {name:'Save profile'})).toBeDisabled();
    fireEvent.change(screen.getByLabelText('Profile display name'), {target:{value:'New name'}});
    expect(screen.getByRole('status')).toHaveTextContent('unsaved profile changes');
    fireEvent.click(screen.getByRole('button', {name:'Discard changes'}));
    expect(screen.getByLabelText('Profile display name')).toHaveValue('Operator');
    expect(api.patch).not.toHaveBeenCalled();
  });

  it('guards close and Escape, keeps the draft, and only discards explicitly', async () => {
    await mount();
    fireEvent.change(screen.getByLabelText('Profile display name'), {target:{value:'Unsaved'}});
    fireEvent.click(screen.getByRole('button', {name:'Close profile'}));
    expect(screen.getByRole('dialog', {name:'Unsaved account changes'})).toBeVisible();
    fireEvent.keyDown(document, {key:'Escape'});
    expect(screen.getByLabelText('Profile display name')).toHaveValue('Unsaved');
    fireEvent.click(screen.getByRole('button', {name:'Close profile'}));
    fireEvent.click(screen.getByRole('button', {name:'Discard and close'}));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(window.location.search).toBe('?filter=open');
    expect(window.location.hash).toBe('#watchlist');
    expect(window.history.state).toEqual({workspace:'keep'});
    expect(api.patch).not.toHaveBeenCalled();
  });

  it('retains drafts on rejected saves and prevents dismissal during a pending save', async () => {
    let rejectSave!: (error: Error) => void;
    vi.mocked(api.patch).mockReturnValue(new Promise((_, reject) => {rejectSave = reject;}));
    await mount();
    fireEvent.change(screen.getByLabelText('Profile display name'), {target:{value:'Pending'}});
    fireEvent.click(screen.getByRole('button', {name:'Save profile'}));
    expect(screen.getByRole('button', {name:'Close profile'})).toBeDisabled();
    expect(screen.getByLabelText('Profile display name')).toBeDisabled();
    fireEvent.keyDown(document, {key:'Escape'});
    expect(screen.getByRole('dialog', {name:'SterlingHQ profile'})).toBeVisible();
    rejectSave(new Error('Connection unavailable'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Connection unavailable');
    expect(screen.getByLabelText('Profile display name')).toHaveValue('Pending');
    expect(screen.getByRole('button', {name:'Save profile'})).toBeEnabled();
  });

  it('uses the confirmed server identity as the new saved baseline', async () => {
    vi.mocked(api.patch).mockResolvedValue({...profile, display_name:'Saved'});
    await mount();
    fireEvent.change(screen.getByLabelText('Profile display name'), {target:{value:'Saved'}});
    fireEvent.click(screen.getByRole('button', {name:'Save profile'}));
    await waitFor(() => expect(screen.getByRole('button', {name:'Save profile'})).toBeDisabled());
    fireEvent.click(screen.getByRole('button', {name:'Close profile'}));
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('shows only selected Appearance content and retains the route', async () => {
    await mount();
    fireEvent.click(screen.getByRole('button',{name:'Back to account settings'}));
    fireEvent.click(screen.getByRole('button',{name:'Appearance Studio'}));
    expect(screen.queryByRole('region',{name:'My profile'})).toBeNull();
    expect(screen.queryByRole('region',{name:'Account security'})).toBeNull();
    expect(screen.queryByRole('tablist',{name:'Account settings sections'})).toBeNull();
    expect(window.location.search).toBe('?filter=open&account=appearance');
    await act(async () => {await vi.dynamicImportSettled();});
    expect(await screen.findByRole('region',{name:'Themes and appearance'})).toBeVisible();
    expect(screen.getByRole('button',{name:'Apply Stellar Dark'})).toBeVisible();
  });

  it('restores the valid account section on load without writing credentials to the URL', async () => {
    window.history.replaceState({}, '', '/kite?account=security');
    const client = new QueryClient({defaultOptions:{queries:{retry:false}}});
    render(<QueryClientProvider client={client}><ProfileMenu/></QueryClientProvider>);
    expect(await screen.findByRole('heading', {name:'Account security'})).toBeVisible();
    expect(screen.getByRole('region',{name:'Account security'})).toBeVisible();
    fireEvent.change(screen.getByLabelText('New SterlingHQ password'), {target:{value:'example-passphrase'}});
    expect(window.location.search).toBe('?account=security');
  });

  it('opens account deep links in Classic too, without Stellar content or discard prompts', async () => {
    useAppearance.setState({settings:{...DEFAULT_APPEARANCE,preset:''}});
    window.history.replaceState({}, '', '/?account=security');
    const client = new QueryClient({defaultOptions:{queries:{retry:false}}});
    render(<QueryClientProvider client={client}><ProfileMenu/></QueryClientProvider>);
    // Account links (e.g. the account menu's Appearance entry) work in every theme.
    expect(await screen.findByRole('dialog')).toBeInTheDocument();
    expect(screen.queryByRole('heading', {name:'Your profile'})).toBeNull();
    fireEvent.click(screen.getByRole('button', {name:'Close profile'}));
    expect(screen.queryByRole('dialog')).toBeNull();
    // Closing clears the link this panel restored, so a reload does not reopen it.
    expect(window.location.search).toBe('');
  });
});

it('uses LightV2 account hierarchy, full sections, and unsaved-change protection',async()=>{
  useAppearance.setState({settings:{...DEFAULT_APPEARANCE,preset:'lightv2',base:'light'}});
  await mount();
  expect(screen.queryByRole('tablist',{name:'Account settings sections'})).toBeNull();
  expect(screen.getByRole('heading',{name:'Your profile'})).toBeVisible();
  fireEvent.click(screen.getByRole('button',{name:'Back to account settings'}));
  fireEvent.click(screen.getByRole('button',{name:'Appearance Studio'}));
  expect(await screen.findByRole('heading',{name:'Appearance'})).toBeVisible();
  expect(screen.getByRole('button',{name:'Apply LightV2'})).toBeVisible();
  fireEvent.click(screen.getByRole('button',{name:'Back to account settings'}));
  fireEvent.click(screen.getByRole('button',{name:'My profile'}));
  fireEvent.change(screen.getByLabelText('Profile display name'),{target:{value:'Draft light V2'}});
  fireEvent.click(screen.getByRole('button',{name:'Close profile'}));
  expect(screen.getByRole('dialog',{name:'Unsaved account changes'})).toBeVisible();
  expect(api.patch).not.toHaveBeenCalled();
});

it('shows only the selected account view on mobile', async () => {
  vi.stubGlobal('matchMedia', vi.fn(() => ({
    matches:true,addEventListener:vi.fn(),removeEventListener:vi.fn(),
  })));
  await mount();
  expect(screen.getByRole('region',{name:'My profile'})).toBeVisible();
  expect(screen.queryByRole('tablist',{name:'Account settings sections'})).toBeNull();
  expect(screen.queryByRole('region',{name:'Account security'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Back to account settings'}));
  expect(screen.getByRole('region',{name:'SterlingHQ account overview'})).toBeVisible();
});

it('marks password mismatch with an associated error without sending security changes', async () => {
  await mount();
  fireEvent.click(screen.getByRole('button',{name:'Back to account settings'}));
  fireEvent.click(screen.getByRole('button',{name:'Account security'}));
  fireEvent.change(screen.getByLabelText('New SterlingHQ password'),{target:{value:'a-long-passphrase'}});
  fireEvent.change(screen.getByLabelText('Confirm SterlingHQ password'),{target:{value:'different'}});
  const confirm = screen.getByLabelText('Confirm SterlingHQ password');
  expect(confirm).toHaveAttribute('aria-invalid','true');
  expect(document.getElementById(confirm.getAttribute('aria-describedby')!)).toHaveTextContent('Passwords do not match');
  expect(screen.getByRole('button',{name:'Update security'})).toBeDisabled();
  fireEvent.click(screen.getByRole('button',{name:'Close profile'}));
  expect(screen.getByRole('dialog',{name:'Unsaved account changes'})).toBeVisible();
  expect(api.post).not.toHaveBeenCalled();
});

it('preserves a draft when the server does not confirm the requested profile fields', async () => {
  vi.mocked(api.patch).mockResolvedValue({...profile,display_name:'Old server name'});
  await mount();
  fireEvent.change(screen.getByLabelText('Profile display name'),{target:{value:'Requested name'}});
  fireEvent.click(screen.getByRole('button',{name:'Save profile'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('did not confirm the display name');
  expect(screen.getByLabelText('Profile display name')).toHaveValue('Requested name');
  expect(screen.getByRole('button',{name:'Save profile'})).toBeEnabled();
});

it('opens the requested account destination without a duplicate menu flow',async()=>{
  await mount();
  window.dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:'appearance'}}));
  expect(await screen.findByRole('heading',{name:'Appearance'})).toBeVisible();
  expect(window.location.search).toContain('account=appearance');
});


it('uses one mobile account sheet for overview, Appearance Studio, and Back without losing workspace location',async()=>{
  vi.stubGlobal('matchMedia',vi.fn(()=>({
    matches:true,addEventListener:vi.fn(),removeEventListener:vi.fn(),
  })));
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={client}><ProfileMenu hiddenTrigger/></QueryClientProvider>);
  act(()=>window.dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:'overview'}})));
  const overview=await screen.findByRole('region',{name:'SterlingHQ account overview'});
  expect(overview).toBeInTheDocument();
  expect(screen.getByRole('dialog',{name:'SterlingHQ profile'})).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button',{name:'Appearance Studio'}));
  expect(screen.getByRole('region',{name:'Appearance'})).toBeVisible();
  expect(screen.queryByRole('region',{name:'My profile'})).toBeNull();
  expect(screen.queryByRole('button',{name:'Previous account section'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Back to account settings'}));
  expect(screen.getByRole('region',{name:'SterlingHQ account overview'})).toBeInTheDocument();
  // "All account settings" returns to overview instead of creating a
  // second Back destination that would reopen the previous section.
  expect(screen.queryByRole('button',{name:'Back to account settings'})).toBeNull();
  expect(window.location.pathname).toBe('/kite');
  expect(window.location.search).toContain('account=overview');
  fireEvent.click(screen.getByRole('button',{name:'Close profile'}));
  expect(screen.queryByRole('dialog',{name:'SterlingHQ profile'})).toBeNull();
  expect(window.location.search).toBe('?filter=open');
  expect(window.location.hash).toBe('#watchlist');
});


it('exposes Navigation & shortcuts as an account section on mobile and desktop',async()=>{
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={client}><ProfileMenu hiddenTrigger/></QueryClientProvider>);
  act(()=>window.dispatchEvent(new CustomEvent('sterling-open-profile',
    {detail:{section:'navigation'}})));
  const region=await screen.findByRole('region',{name:'Navigation & shortcuts'});
  expect(region).toHaveAttribute('id','sterling-profile-panel-navigation');
  expect(screen.queryByRole('tablist',{name:'Account settings sections'})).toBeNull();
  await act(async()=>{await vi.dynamicImportSettled();});
  expect(await screen.findByRole('region',{name:'Navigation options'})).toBeVisible();
  expect(screen.getByRole('region',{name:'Desktop bookmarks'})).toBeVisible();
  expect(screen.getByRole('region',{name:'Pinned drawer shortcuts'})).toBeVisible();
  fireEvent.click(screen.getByRole('button',{name:'Close profile'}));
  expect(screen.queryByRole('dialog',{name:'SterlingHQ profile'})).toBeNull();
});
