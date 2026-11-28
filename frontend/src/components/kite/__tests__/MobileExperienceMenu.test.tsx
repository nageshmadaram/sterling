import {beforeEach,afterEach,it,expect,vi} from 'vitest';
import {render,screen,fireEvent,cleanup,waitFor} from '@testing-library/react';
import {MobileExperienceMenu} from '../MobileExperienceMenu';
import {readExperienceOptions,useExperienceOptions} from '../../../store/useExperienceOptions';
import {useAppearance, DEFAULT_APPEARANCE} from '../../../appearance/store';
import {useStore} from '../../../store/useStore';
vi.mock('../ProfileMenu',()=>({useSterlingProfile:()=>({data:{username:'Member',photo:''}})}));
beforeEach(()=>{useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:''});localStorage.clear();useExperienceOptions.setState({options:readExperienceOptions()});HTMLDialogElement.prototype.showModal=function(){this.setAttribute('open','');};HTMLDialogElement.prototype.close=function(){this.removeAttribute('open');};});
afterEach(()=>{cleanup();useAppearance.getState().replace(DEFAULT_APPEARANCE);useStore.getState().setTheme('light');});
it('separates account options from the navigation drawer',async()=>{
  const options=useExperienceOptions.getState().options;useExperienceOptions.setState({options:{...options,navHidden:['astro']}});
  const navigate=vi.fn();
  render(<><div id="sterling-mobile-header-actions"/><MobileExperienceMenu activeNav="dashboard" onNavClick={navigate} tools={[{id:'astro',label:'Astrology'},{id:'orders',label:'Orders'}]}/></>);
  expect(document.getElementById('sterling-mobile-header-actions')?.querySelector('.account-menu-trigger')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  expect(screen.queryByRole('button',{name:'Astrology'})).toBeNull();
  expect(screen.queryByRole('button',{name:'Orders'})).toBeNull();
  expect(screen.getByRole('button',{name:'Profile & security'})).toBeVisible();
  expect(screen.getByRole('button',{name:'Light'})).toBeVisible();
  fireEvent(window,new Event('sterling-home'));
  fireEvent.click(screen.getByRole('button',{name:'Open navigation'}));
  fireEvent.click(screen.getAllByRole('button',{name:'Orders'})[0]);
  expect(navigate).toHaveBeenCalledWith('orders');
  expect(document.querySelector('.sterling-classic-nav-backdrop')).toHaveAttribute('data-state','closing');
  await waitFor(()=>expect(screen.queryByRole('dialog')).toBeNull());
});
it('closes the menu when Home is activated',()=>{
  render(<><div id="sterling-mobile-header-actions"/><MobileExperienceMenu activeNav="dashboard" onNavClick={vi.fn()}/></>);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  fireEvent(window,new Event('sterling-home'));
  expect(screen.queryByRole('dialog')).toBeNull();
});


it('offers and applies Europe inside the actual KITE mobile menu',()=>{
  render(<><div id="sterling-mobile-header-actions"/><MobileExperienceMenu activeNav="dashboard" onNavClick={vi.fn()}/></>);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  fireEvent.click(screen.getByText('More themes'));
  const europe=screen.getByRole('button',{name:/Europe/});
  expect(europe).toBeVisible();
  expect(europe).toHaveAttribute('aria-pressed','false');
  fireEvent.click(europe);
  expect(useAppearance.getState().settings.preset).toBe('europe');
  expect(useAppearance.getState().settings.base).toBe('light');
  expect(useStore.getState().theme).toBe('light');
  expect(screen.queryByRole('dialog')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  fireEvent.click(screen.getByText('More themes'));
  expect(screen.getByRole('button',{name:/Europe/})).toHaveAttribute('aria-pressed','true');
});

it('marks the selected Light, Dark or Europe appearance in the existing mobile menu',()=>{
  render(<><div id="sterling-mobile-header-actions"/><MobileExperienceMenu activeNav="dashboard" onNavClick={vi.fn()}/></>);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  fireEvent.click(screen.getByText('More themes'));
  const light=screen.getByRole('button',{name:'Light'});
  expect(light).toHaveAttribute('aria-pressed','true');
  fireEvent.click(screen.getByRole('button',{name:'Dark'}));
  expect(screen.getByRole('button',{name:'Dark'})).toHaveAttribute('aria-pressed','true');
  expect(light).toHaveAttribute('aria-pressed','false');
  fireEvent.click(screen.getByRole('button',{name:/Europe/}));
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  expect(screen.getByRole('button',{name:/Europe/})).toHaveAttribute('aria-pressed','true');
  expect(screen.getByRole('button',{name:'Dark'})).toHaveAttribute('aria-pressed','false');
  fireEvent.click(screen.getByRole('button',{name:'Light'}));
  expect(screen.getByRole('button',{name:'Light'})).toHaveAttribute('aria-pressed','true');
  expect(screen.getByRole('button',{name:/Europe/})).toHaveAttribute('aria-pressed','false');
});

it('offers Magic and Magic Dark beside Europe in the KITE mobile menu',()=>{
  render(<><div id="sterling-mobile-header-actions"/><MobileExperienceMenu activeNav="dashboard" onNavClick={vi.fn()}/></>);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  fireEvent.click(screen.getByText('More themes'));
  fireEvent.click(screen.getByRole('button',{name:'Magic Dark'}));
  expect(useAppearance.getState().settings).toMatchObject({preset:'magic-dark',base:'dark'});
  expect(useStore.getState().theme).toBe('dark');
  expect(screen.queryByRole('dialog')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  expect(screen.getByRole('button',{name:'Magic Dark'})).toHaveAttribute('aria-pressed','true');
  expect(screen.getByRole('button',{name:'Magic'})).toHaveAttribute('aria-pressed','false');
  expect(screen.getByRole('button',{name:'Dark'})).toHaveAttribute('aria-pressed','false');
  expect(screen.getByRole('button',{name:/Europe/})).toHaveAttribute('aria-pressed','false');
});

it('does not duplicate or relocate a header-owned navigation trigger',()=>{
  render(<><div id="sterling-mobile-header-actions"/><MobileExperienceMenu activeNav="dashboard" onNavClick={vi.fn()} navigationInHeader/></>);
  expect(screen.queryByRole('button',{name:'Open navigation'})).toBeNull();
  expect(screen.getByRole('button',{name:'Search watchlist'})).toBeVisible();
  expect(screen.getByRole('button',{name:'Menu'})).toBeVisible();
});
