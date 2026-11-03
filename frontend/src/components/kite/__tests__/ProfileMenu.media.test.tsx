import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {beforeEach,afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {ProfileMenu} from '../ProfileMenu';

vi.mock('../../../utils/api',()=>({api:{get:vi.fn(async()=>({username:'operator',display_name:'Operator',photo:'',role:'operator',user_id:'1'})),patch:vi.fn()}}));
vi.mock('../../../hooks/useMobileBackLayer',()=>({useMobileBackLayer:()=>{}}));
vi.mock('../ProfilePhotoCropper',()=>({ProfilePhotoCropper:()=>null}));
vi.mock('../PushSettings',()=>({disconnectPushDevice:vi.fn()}));
vi.mock('../../dimensional/DimensionalDrawingViewer',()=>({default:({onClose}:{onClose:()=>void})=><div role="dialog" aria-label="Dimensional drawings"><button onClick={onClose}>Close dimensional drawings</button></div>}));

beforeEach(()=>{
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
});
