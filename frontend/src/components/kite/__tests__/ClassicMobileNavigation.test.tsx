// @vitest-environment jsdom
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {ClassicMobileNavigation} from '../ClassicMobileNavigation';
import {normalizeExperienceOptions,useExperienceOptions} from '../../../store/useExperienceOptions';

vi.mock('../../../hooks/useNavigationSwipe',()=>({useNavigationSwipe:()=>{}}));
vi.mock('../../../hooks/useMobileBackLayer',()=>({useMobileBackLayer:()=>{}}));
vi.mock('../../../hooks/useModalLayer',()=>({useModalLayer:()=>{}}));

beforeEach(()=>{
  useExperienceOptions.setState({options:normalizeExperienceOptions({})});
});
afterEach(()=>cleanup());

describe('Classic mobile navigation discovery',()=>{
  it('opens a left drawer with five pinned items and collapsed ordinary groups',()=>{
    const navigate=vi.fn();
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={navigate}/>);
    const trigger=screen.getByRole('button',{name:'Open navigation'});
    expect(trigger).toHaveAttribute('aria-expanded','false');
    expect(trigger.querySelector('.sg-glyph--nav-breadcrumb')).not.toBeNull();
    fireEvent.click(trigger);
    const drawer=screen.getByRole('dialog',{name:'Arc navigation'});
    expect(trigger).toHaveAttribute('aria-expanded','true');
    const pinned=within(drawer).getByText('Pinned').closest('details');
    expect(pinned).toHaveAttribute('open');
    expect(pinned?.querySelectorAll('button')).toHaveLength(5);
    expect(within(drawer).getByText('Trading').closest('details')).not.toHaveAttribute('open');
    expect(within(drawer).getByText('Research').closest('details')).not.toHaveAttribute('open');
    expect(within(drawer).getByText('System').closest('details')).not.toHaveAttribute('open');
    fireEvent.click(within(drawer).getByRole('button',{name:'Positions'}));
    expect(navigate).toHaveBeenCalledWith('positions');
    expect(screen.queryByRole('dialog',{name:'Arc navigation'})).toBeNull();
  });

  it('keeps the drawer open when a guarded destination rejects navigation',()=>{
    const navigate=vi.fn(()=>false);
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={navigate}/>);
    fireEvent.click(screen.getByRole('button',{name:'Open navigation'}));
    const drawer=screen.getByRole('dialog',{name:'Arc navigation'});
    fireEvent.click(within(drawer).getByRole('button',{name:'Positions'}));
    expect(navigate).toHaveBeenCalledOnce();
    expect(navigate).toHaveBeenCalledWith('positions');
    expect(drawer).toBeInTheDocument();
    expect(within(drawer).getByRole('button',{name:'Close navigation'})).toBeInTheDocument();
  });

  it('keeps user-hidden shortcuts discoverable and preserves authorization gates',()=>{
    useExperienceOptions.setState({options:normalizeExperienceOptions({
      navHidden:['pcr'],extendedVersionEnabled:false,pinnedNavigation:['pcr','options-intelligence'],
    })});
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    fireEvent.click(screen.getByRole('button',{name:'Open navigation'}));
    const drawer=screen.getByRole('dialog',{name:'Arc navigation'});
    expect(within(drawer).getByRole('button',{name:'PCR'})).toBeInTheDocument();
    expect(within(drawer).queryByRole('button',{name:'Options Intelligence'})).toBeNull();
  });

  it('keeps only destinations in the drawer and the terminal emblem in its header',()=>{
    render(<ClassicMobileNavigation activeNav="dashboard" onNavClick={vi.fn()}/>);
    fireEvent.click(screen.getByRole('button',{name:'Open navigation'}));
    const drawer=screen.getByRole('dialog',{name:'Arc navigation'});
    expect(drawer.querySelector('.sterling-classic-nav-brand svg')).not.toBeNull();
    for(const label of ['Customize navigation & shortcuts','Appearance Studio','Profile & account']){
      expect(within(drawer).queryByRole('button',{name:label})).toBeNull();
    }
    fireEvent.click(within(drawer).getByRole('button',{name:'Close navigation'}));
    expect(screen.queryByRole('dialog',{name:'Arc navigation'})).toBeNull();
  });
});
