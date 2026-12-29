import {useAppearance,DEFAULT_APPEARANCE} from '../../../appearance/store';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {beforeAll,beforeEach,afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {ProfileMenu} from '../ProfileMenu';
import {api} from '../../../utils/api';
import {DEFAULT_ICONS8_OPTIONS,useIcons8Experience} from '../../../store/useIcons8Experience';
import {MOOSE_STUDIO_AVATARS} from '../../icons8/icons8Assets';

vi.mock('../../../utils/api',async importOriginal=>({...await importOriginal<typeof import('../../../utils/api')>(),api:{get:vi.fn(async()=>({username:'operator',display_name:'Operator',photo:'',role:'operator',user_id:'1'})),patch:vi.fn()}}));
vi.mock('../../../hooks/useMobileBackLayer',()=>({useMobileBackLayer:()=>{}}));
vi.mock('../ProfilePhotoCropper',()=>({ProfilePhotoCropper:()=>null}));
vi.mock('../PushSettings',()=>({disconnectPushDevice:vi.fn()}));

// Only the 2D avatar rasteriser gets a stub; WebGL requests (the Clay loader
// preview inside Appearance) get null, as on a device without WebGL.
function stubCanvas2d(){
  const ctx={drawImage:vi.fn()} as unknown as CanvasRenderingContext2D;
  vi.spyOn(HTMLCanvasElement.prototype,'getContext').mockImplementation(((type:string)=>type==='2d'?ctx:null) as typeof HTMLCanvasElement.prototype.getContext);
}

// Appearance is a lazy chunk; load it once up front so the first test's
// findByRole is not racing a cold import of the glyph/loader modules.
beforeAll(async()=>{await import('../../icons8/Icons8ProfileSection');});

beforeEach(()=>{
  window.history.replaceState({},'','/radio');
  useAppearance.setState({settings:{...DEFAULT_APPEARANCE,preset:''}});
  useIcons8Experience.setState({options:{...DEFAULT_ICONS8_OPTIONS}});
  vi.mocked(api.patch).mockReset();
  vi.stubGlobal('matchMedia',vi.fn((query:string)=>({
    matches:query.includes('min-width: 1024px'),
    addEventListener:vi.fn(),removeEventListener:vi.fn(),
  })));
});
afterEach(()=>{cleanup();document.body.style.overflow='';document.body.removeAttribute('inert');vi.restoreAllMocks();vi.unstubAllGlobals();});

describe('profile modal interaction shield',()=>{
  function mount(mediaKind?:'tv'|'radio'){
    const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
    return render(<QueryClientProvider client={client}><div className="term-root"><ProfileMenu mediaKind={mediaKind}/></div></QueryClientProvider>);
  }
  it('inerts the background and closes reliably on backdrop click',()=>{
    mount();
    fireEvent.click(screen.getByRole('button',{name:'SterlingHQ account profile'}));
    const modal=screen.getByRole('dialog',{name:'SterlingHQ profile'});
    expect(modal).toBeInTheDocument();
    expect(document.querySelector('.term-root')).toHaveAttribute('inert');
    expect(document.body.style.overflow).toBe('hidden');
    fireEvent.click(modal);
    expect(screen.queryByRole('dialog',{name:'SterlingHQ profile'})).not.toBeInTheDocument();
    expect(document.querySelector('.term-root')).not.toHaveAttribute('inert');
  });
  it.each(['tv','radio'] as const)('opens profile security from %s',mediaKind=>{
    mount(mediaKind);
    fireEvent.click(screen.getByRole('button',{name:'SterlingHQ account profile'}));
    expect(screen.getByRole('dialog',{name:'SterlingHQ profile'})).toBeInTheDocument();
    expect(screen.getByRole('button',{name:'Close profile'})).toBeInTheDocument();
  });

  it('keeps the backdrop from capturing panel taps and has working close button',()=>{
    mount();
    fireEvent.click(screen.getByRole('button',{name:'SterlingHQ account profile'}));
    fireEvent.click(screen.getByRole('button',{name:'Close profile'}));
    expect(screen.queryByRole('dialog',{name:'SterlingHQ profile'})).not.toBeInTheDocument();
  });
  it('defers illustrated-avatar persistence until the backend confirms profile save',async()=>{
    class MockImage {
      onload:(()=>void)|null=null;
      set src(_value:string){this.onload?.();}
    }
    vi.stubGlobal('Image',MockImage);
    stubCanvas2d();
    vi.spyOn(HTMLCanvasElement.prototype,'toDataURL').mockReturnValue('data:image/png;base64,QUJD');
    const avatar=MOOSE_STUDIO_AVATARS[1];
    vi.mocked(api.patch).mockResolvedValue({
      username:'operator',display_name:'Operator',
      photo:'data:image/png;base64,QUJD',role:'operator',user_id:'1',
    });
    mount();
    fireEvent.click(screen.getByRole('button',{name:'SterlingHQ account profile'}));
    await waitFor(()=>expect(screen.getByRole('button',{name:'Appearance Studio'})).toBeVisible());
    fireEvent.click(screen.getByRole('button',{name:'Appearance Studio'}));
    fireEvent.click(await screen.findByRole('button',{name:'Select avatar: '+avatar.name},{timeout:5000}));
    await screen.findByRole('region',{name:'My profile'});
    expect(useIcons8Experience.getState().options.curatedAvatar).toBe(DEFAULT_ICONS8_OPTIONS.curatedAvatar);
    await waitFor(()=>expect(screen.getByRole('button',{name:'Save profile'})).not.toBeDisabled());
    fireEvent.click(screen.getByRole('button',{name:'Save profile'}));
    await waitFor(()=>expect(api.patch).toHaveBeenCalledWith('/api/v1/auth/profile',{
      display_name:'Operator',photo:'data:image/png;base64,QUJD',
    }));
    await waitFor(()=>expect(useIcons8Experience.getState().options.curatedAvatar).toBe(avatar.id));
  });

  it('rejects an avatar preference when a legacy backend does not echo the saved photo',async()=>{
    class MockImage {
      onload:(()=>void)|null=null;
      set src(_value:string){this.onload?.();}
    }
    vi.stubGlobal('Image',MockImage);
    stubCanvas2d();
    vi.spyOn(HTMLCanvasElement.prototype,'toDataURL')
      .mockReturnValue('data:image/png;base64,QUJD');
    vi.mocked(api.patch).mockResolvedValue({
      username:'operator',display_name:'Operator',
      photo:'',role:'operator',user_id:'1',
    });
    mount();
    fireEvent.click(screen.getByRole('button',{name:'SterlingHQ account profile'}));
    await waitFor(()=>expect(screen.getByRole('button',{name:'Appearance Studio'})).toBeVisible());
    fireEvent.click(screen.getByRole('button',{name:'Appearance Studio'}));
    fireEvent.click(await screen.findByRole('button',{name:'Select avatar: '+MOOSE_STUDIO_AVATARS[1].name},{timeout:5000}));
    await screen.findByRole('region',{name:'My profile'});
    fireEvent.click(screen.getByRole('button',{name:'Save profile'}));
    await waitFor(()=>expect(screen.getByRole('alert')).toHaveTextContent('server did not confirm'));
    expect(useIcons8Experience.getState().options.curatedAvatar).toBe(DEFAULT_ICONS8_OPTIONS.curatedAvatar);
  });

  it('does not record an unsaved avatar when profile is closed',async()=>{
    class MockImage {
      onload:(()=>void)|null=null;
      set src(_value:string){this.onload?.();}
    }
    vi.stubGlobal('Image',MockImage);
    stubCanvas2d();
    vi.spyOn(HTMLCanvasElement.prototype,'toDataURL').mockReturnValue('data:image/png;base64,QUJD');
    const avatar=MOOSE_STUDIO_AVATARS[1];
    mount();
    fireEvent.click(screen.getByRole('button',{name:'SterlingHQ account profile'}));
    await waitFor(()=>expect(screen.getByRole('button',{name:'Appearance Studio'})).toBeVisible());
    fireEvent.click(screen.getByRole('button',{name:'Appearance Studio'}));
    fireEvent.click(await screen.findByRole('button',{name:'Select avatar: '+avatar.name},{timeout:5000}));
    await screen.findByRole('region',{name:'My profile'});
    fireEvent.click(screen.getByRole('button',{name:'Close profile'}));
    expect(useIcons8Experience.getState().options.curatedAvatar).toBe(DEFAULT_ICONS8_OPTIONS.curatedAvatar);
    expect(api.patch).not.toHaveBeenCalled();
  });

  it('opens one accessible region for each account destination', async () => {
    mount();
    fireEvent.click(screen.getByRole('button', {name: 'SterlingHQ account profile'}));
    for (const [section,label] of [['profile','My profile'],['appearance','Appearance Studio'],['security','Account security'],['sessions','Active sessions']]) {
      fireEvent.click(screen.getByRole('button',{name:label}));
      await waitFor(()=>expect(document.getElementById('sterling-profile-panel-'+section)).toBeVisible());
      expect(document.querySelectorAll('.profile-section-body')).toHaveLength(1);
      fireEvent.click(screen.getByRole('button',{name:'Back to account settings'}));
      expect(document.getElementById('sterling-profile-panel-'+section)).toBeNull();
    }
  });

  it('requires confirmation before revoking every device session', async () => {
    const confirmDialog = vi.spyOn(window, 'confirm').mockReturnValue(false);
    mount();
    fireEvent.click(screen.getByRole('button', {name: 'SterlingHQ account profile'}));
    await waitFor(() => expect(screen.getByRole('button', {name: 'Active sessions'})).toBeVisible());
    fireEvent.click(screen.getByRole('button', {name: 'Active sessions'}));
    fireEvent.click(screen.getByRole('button', {name: 'Sign out all sessions'}));
    expect(confirmDialog).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('dialog', {name: 'SterlingHQ profile'})).toBeVisible();
  });
});
