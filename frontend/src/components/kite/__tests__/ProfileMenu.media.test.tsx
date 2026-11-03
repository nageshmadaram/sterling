import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {beforeEach,afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {ProfileMenu} from '../ProfileMenu';
import {api} from '../../../utils/api';
import {DEFAULT_ICONS8_OPTIONS,useIcons8Experience} from '../../../store/useIcons8Experience';
import {MOOSE_STUDIO_AVATARS} from '../../icons8/icons8Assets';

vi.mock('../../../utils/api',()=>({api:{get:vi.fn(async()=>({username:'operator',display_name:'Operator',photo:'',role:'operator',user_id:'1'})),patch:vi.fn()}}));
vi.mock('../../../hooks/useMobileBackLayer',()=>({useMobileBackLayer:()=>{}}));
vi.mock('../ProfilePhotoCropper',()=>({ProfilePhotoCropper:()=>null}));
vi.mock('../PushSettings',()=>({disconnectPushDevice:vi.fn()}));
vi.mock('../../dimensional/DimensionalDrawingViewer',()=>({default:({onClose}:{onClose:()=>void})=><div role="dialog" aria-label="Dimensional drawings"><button onClick={onClose}>Close dimensional drawings</button></div>}));

beforeEach(()=>{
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
    fireEvent.click(screen.getByRole('button',{name:'Sterling account profile'}));
    const modal=screen.getByRole('dialog',{name:'Sterling profile'});
    expect(modal).toBeInTheDocument();
    expect(document.querySelector('.term-root')).toHaveAttribute('inert');
    expect(document.body.style.overflow).toBe('hidden');
    fireEvent.click(modal);
    expect(screen.queryByRole('dialog',{name:'Sterling profile'})).not.toBeInTheDocument();
    expect(document.querySelector('.term-root')).not.toHaveAttribute('inert');
  });
  it('launches dimensional drawings from profile without keeping nested modal layers',async()=>{
    mount();
    fireEvent.click(screen.getByRole('button',{name:'Sterling account profile'}));
    fireEvent.click(screen.getByRole('button',{name:'Open dimensional drawings'}));
    expect(screen.queryByRole('dialog',{name:'Sterling profile'})).not.toBeInTheDocument();
    await waitFor(()=>expect(screen.getByRole('dialog',{name:'Dimensional drawings'})).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button',{name:'Close dimensional drawings'}));
    await waitFor(()=>expect(screen.queryByRole('dialog',{name:'Dimensional drawings'})).not.toBeInTheDocument());
  });
  it.each(['tv','radio'] as const)('does not offer dimensional drawing from %s profile security',mediaKind=>{
    mount(mediaKind);
    fireEvent.click(screen.getByRole('button',{name:'Sterling account profile'}));
    expect(screen.getByRole('dialog',{name:'Sterling profile'})).toBeInTheDocument();
    expect(screen.queryByRole('button',{name:'Open dimensional drawings'})).toBeNull();
    expect(screen.queryByRole('dialog',{name:'Dimensional drawings'})).toBeNull();
    expect(screen.getByRole('button',{name:'Close profile'})).toBeInTheDocument();
  });

  it('hides dimensional drawings in profile security on non-desktop devices',()=>{
    vi.stubGlobal('matchMedia',vi.fn(()=>({
      matches:false,addEventListener:vi.fn(),removeEventListener:vi.fn(),
    })));
    mount();
    fireEvent.click(screen.getByRole('button',{name:'Sterling account profile'}));
    expect(screen.queryByRole('button',{name:'Open dimensional drawings'})).toBeNull();
    expect(screen.queryByRole('dialog',{name:'Dimensional drawings'})).toBeNull();
    expect(screen.getByRole('button',{name:'Close profile'})).toBeInTheDocument();
  });
  it('keeps the backdrop from capturing panel taps and has working close button',()=>{
    mount();
    fireEvent.click(screen.getByRole('button',{name:'Sterling account profile'}));
    fireEvent.click(screen.getByRole('button',{name:'Close profile'}));
    expect(screen.queryByRole('dialog',{name:'Sterling profile'})).not.toBeInTheDocument();
  });
  it('defers illustrated-avatar persistence until the backend confirms profile save',async()=>{
    class MockImage {
      onload:(()=>void)|null=null;
      set src(_value:string){this.onload?.();}
    }
    vi.stubGlobal('Image',MockImage);
    vi.spyOn(HTMLCanvasElement.prototype,'getContext').mockReturnValue({
      drawImage:vi.fn(),
    } as unknown as CanvasRenderingContext2D);
    vi.spyOn(HTMLCanvasElement.prototype,'toDataURL').mockReturnValue('data:image/png;base64,QUJD');
    const avatar=MOOSE_STUDIO_AVATARS[1];
    vi.mocked(api.patch).mockResolvedValue({
      username:'operator',display_name:'Operator',
      photo:'data:image/png;base64,QUJD',role:'operator',user_id:'1',
    });
    mount();
    fireEvent.click(screen.getByRole('button',{name:'Sterling account profile'}));
    await waitFor(()=>expect(screen.getByRole('tab',{name:/Appearance/})).toBeVisible());
    fireEvent.click(screen.getByRole('tab',{name:/Appearance/}));
    fireEvent.click(await screen.findByRole('button',{name:'Select avatar: '+avatar.name}));
    await waitFor(()=>expect(screen.getByRole('tab',{name:/Profile/})).toHaveAttribute('aria-selected','true'));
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
    vi.spyOn(HTMLCanvasElement.prototype,'getContext').mockReturnValue({
      drawImage:vi.fn(),
    } as unknown as CanvasRenderingContext2D);
    vi.spyOn(HTMLCanvasElement.prototype,'toDataURL')
      .mockReturnValue('data:image/png;base64,QUJD');
    vi.mocked(api.patch).mockResolvedValue({
      username:'operator',display_name:'Operator',
      photo:'',role:'operator',user_id:'1',
    });
    mount();
    fireEvent.click(screen.getByRole('button',{name:'Sterling account profile'}));
    await waitFor(()=>expect(screen.getByRole('tab',{name:/Appearance/})).toBeVisible());
    fireEvent.click(screen.getByRole('tab',{name:/Appearance/}));
    fireEvent.click(await screen.findByRole('button',{name:'Select avatar: '+MOOSE_STUDIO_AVATARS[1].name}));
    await waitFor(()=>expect(screen.getByRole('tab',{name:/Profile/})).toHaveAttribute('aria-selected','true'));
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
    vi.spyOn(HTMLCanvasElement.prototype,'getContext').mockReturnValue({
      drawImage:vi.fn(),
    } as unknown as CanvasRenderingContext2D);
    vi.spyOn(HTMLCanvasElement.prototype,'toDataURL').mockReturnValue('data:image/png;base64,QUJD');
    const avatar=MOOSE_STUDIO_AVATARS[1];
    mount();
    fireEvent.click(screen.getByRole('button',{name:'Sterling account profile'}));
    await waitFor(()=>expect(screen.getByRole('tab',{name:/Appearance/})).toBeVisible());
    fireEvent.click(screen.getByRole('tab',{name:/Appearance/}));
    fireEvent.click(await screen.findByRole('button',{name:'Select avatar: '+avatar.name}));
    await waitFor(()=>expect(screen.getByRole('tab',{name:/Profile/})).toHaveAttribute('aria-selected','true'));
    fireEvent.click(screen.getByRole('button',{name:'Close profile'}));
    expect(useIcons8Experience.getState().options.curatedAvatar).toBe(DEFAULT_ICONS8_OPTIONS.curatedAvatar);
    expect(api.patch).not.toHaveBeenCalled();
  });

  it('keeps accessible tab targets valid for every account section',async()=>{
    mount();
    fireEvent.click(screen.getByRole('button',{name:'Sterling account profile'}));
    await waitFor(()=>expect(screen.getByRole('tab',{name:/Appearance/})).toBeVisible());
    for(const section of ['profile','appearance','security','sessions']){
      const tab=screen.getByRole('tab',{name:new RegExp('^'+section+'
    const confirm=vi.spyOn(window,'confirm').mockReturnValue(false);
    mount();
    fireEvent.click(screen.getByRole('button',{name:'Sterling account profile'}));
    await waitFor(()=>expect(screen.getByRole('tab',{name:/Sessions/})).toBeVisible());
    fireEvent.click(screen.getByRole('tab',{name:/Sessions/}));
    fireEvent.click(screen.getByRole('button',{name:'Sign out all sessions'}));
    expect(confirm).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('dialog',{name:'Sterling profile'})).toBeVisible();
  });

});
,'i')});
      const id=tab.getAttribute('aria-controls');
      expect(id).toBe('sterling-profile-panel-'+section);
      expect(document.getElementById(id!)).not.toBeNull();
    }
    const appearance=screen.getByRole('tab',{name:'Appearance'});
    fireEvent.click(appearance);
    expect(appearance).toHaveAttribute('aria-selected','true');
    expect(document.getElementById('sterling-profile-panel-appearance')).not.toHaveAttribute('hidden');
    expect(document.getElementById('sterling-profile-panel-profile')).toHaveAttribute('hidden');
  });

  it('requires confirmation before revoking every device session',async()=>{
    const confirm=vi.spyOn(window,'confirm').mockReturnValue(false);
    mount();
    fireEvent.click(screen.getByRole('button',{name:'Sterling account profile'}));
    await waitFor(()=>expect(screen.getByRole('tab',{name:/Sessions/})).toBeVisible());
    fireEvent.click(screen.getByRole('tab',{name:/Sessions/}));
    fireEvent.click(screen.getByRole('button',{name:'Sign out all sessions'}));
    expect(confirm).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('dialog',{name:'Sterling profile'})).toBeVisible();
  });

});
