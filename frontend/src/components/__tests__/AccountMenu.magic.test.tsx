import {beforeEach,afterEach,it,expect,vi} from 'vitest';
import {render,screen,fireEvent,cleanup,waitFor} from '@testing-library/react';
import {AccountMenu} from '../AccountMenu';
import {useAppearance,DEFAULT_APPEARANCE} from '../../appearance/store';
import {useStore} from '../../store/useStore';
const profileFixture=vi.hoisted(()=>({photo:''}));
vi.mock('../kite/ProfileMenu',()=>({useSterlingProfile:()=>({data:{username:'Member',photo:profileFixture.photo}})}));
beforeEach(()=>{
  profileFixture.photo='';
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:''});
  HTMLDialogElement.prototype.showModal=function(){this.setAttribute('open','');};
  HTMLDialogElement.prototype.close=function(){this.removeAttribute('open');};
  vi.stubGlobal('matchMedia',vi.fn((query:string)=>({
    matches:query.includes('min-width: 1024px'),
    addEventListener:vi.fn(),removeEventListener:vi.fn(),
  })));
});
afterEach(()=>{cleanup();vi.unstubAllGlobals();useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:''});useStore.getState().setTheme('light');});

function expandThemes(){
 const list=screen.getByText('More themes').closest('details') as HTMLDetailsElement;
 if(!list.hasAttribute('open')) fireEvent.click(list.querySelector('summary')!);
}

// Home, Administration, TV and Radio render AccountMenu without showEurope.
it.each([undefined,'tv','radio'] as const)('offers Magic outside KITE (mediaKind=%s) while Europe stays KITE-only',mediaKind=>{
  render(<AccountMenu mediaKind={mediaKind}/>);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  expect(screen.queryByRole('button',{name:/Europe/})).toBeNull();
  expandThemes();
  const magic=screen.getByRole('button',{name:'Magic'});
  expect(magic).toHaveAttribute('aria-pressed','false');
  fireEvent.click(magic);
  expect(useAppearance.getState().settings).toMatchObject({preset:'magic',base:'light',accent:''});
  expect(useStore.getState().theme).toBe('light');
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  expandThemes();
  expect(screen.getByRole('button',{name:'Magic'})).toHaveAttribute('aria-pressed','true');
  expect(screen.getByRole('button',{name:'Light'})).toHaveAttribute('aria-pressed','false');
});

it('returns from Magic Dark to classic Dark without leaving the preset selected',()=>{
  render(<AccountMenu/>);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  expandThemes();
  fireEvent.click(screen.getByRole('button',{name:'Magic Dark'}));
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  fireEvent.click(screen.getByRole('button',{name:'Dark'}));
  expect(useAppearance.getState().settings.preset).toBe('');
  expect(screen.getByRole('button',{name:'Dark'})).toHaveAttribute('aria-pressed','true');
  expandThemes();
  expect(screen.getByRole('button',{name:'Magic Dark'})).toHaveAttribute('aria-pressed','false');
});

it.each([undefined,'tv','radio'] as const)('applies circular picture styling to header and account menu (mediaKind=%s)',mediaKind=>{
  profileFixture.photo='data:image/png;base64,cGxhY2Vob2xkZXI=';
  render(<AccountMenu mediaKind={mediaKind}/>);
  const trigger=screen.getByRole('button',{name:'Menu'});
  const triggerPhoto=trigger.querySelector('img');
  expect(triggerPhoto).not.toBeNull();
  expect(triggerPhoto).toHaveClass('account-profile-photo');
  fireEvent.click(trigger);
  const identity=screen.getByRole('button',{name:/Member/});
  // The trigger already shows the photo; do not repeat the avatar inside its dropdown.
  expect(identity.querySelector('img')).toBeNull();
});


it.each(['tv','radio'] as const)('keeps profile and workspace actions in the %s account menu', mediaKind=>{
  render(<AccountMenu mediaKind={mediaKind}/>);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  expect(screen.getByRole('button',{name:'Profile & security'})).toBeInTheDocument();
  expect(screen.getByRole('button',{name:'Switch workspace'})).toBeInTheDocument();
});


it('draws its rows with Sterling glyphs and credits no third-party art', () => {
  const {container}=render(<AccountMenu />);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  const icons=screen.getByRole('switch',{name:'Icons & presentation'});
  expect(icons).toHaveAttribute('aria-checked','true');
  expect(icons.querySelector('svg.sg-glyph--sparkles')).not.toBeNull();
  expect(screen.getByRole('button',{name:'Profile & security'}).querySelector('svg.sg-glyph--user')).not.toBeNull();
  expect(screen.getByRole('button',{name:'Sign out'}).querySelector('svg.sg-glyph--logout')).not.toBeNull();
  expect(screen.getByRole('button',{name:'Close menu'}).querySelector('svg.sg-glyph--close')).not.toBeNull();
  expect(container.ownerDocument.querySelector('a[href*="icons8"]')).toBeNull();
  expect(screen.queryByText(/Icons8/)).toBeNull();
  fireEvent.click(icons);
  expect(icons).toHaveAttribute('aria-checked','false');
  fireEvent.click(icons);
  expect(icons).toHaveAttribute('aria-checked','true');
});

it('offers no dimensional drawings anywhere',()=>{
  render(<AccountMenu/>);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  expect(screen.queryByRole('button',{name:/dimensional/i})).toBeNull();
});

it('groups Stellar settings once and opens Appearance through the account destination',async()=>{
  useStore.getState().setTheme('light');
  useAppearance.getState().update({preset:'stellar',base:'light'});
  const listener=vi.fn();window.addEventListener('sterling-open-profile',listener);
  render(<AccountMenu/>);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  expect(screen.queryByRole('button',{name:'View profile'})).toBeNull();
  expect(screen.queryByRole('button',{name:'Magic Dark'})).toBeNull();
  expect(screen.queryByRole('switch',{name:'Icons & presentation'})).toBeNull();
  expect(screen.getByRole('region',{name:'Account settings'})).toBeVisible();
  fireEvent.click(screen.getByRole('button',{name:/^Appearance/}));
  await waitFor(()=>expect(listener).toHaveBeenCalled());
  expect((listener.mock.calls[0][0] as CustomEvent).detail).toEqual({section:'appearance'});
  window.removeEventListener('sterling-open-profile',listener);
});

it('preserves the focused app action when installation guidance appears',()=>{
  render(<AccountMenu/>);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  const install=screen.getByRole('button',{name:'Install app'});
  install.focus();fireEvent.click(install);
  expect(screen.getByRole('button',{name:'Install app'})).toBe(install);
  expect(document.activeElement).toBe(install);
});

it('opens the full Appearance settings directly from the Classic account menu',async()=>{
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:''});
  const listener=vi.fn();window.addEventListener('sterling-open-profile',listener);
  render(<AccountMenu/>);fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  fireEvent.click(screen.getByRole('button',{name:'Appearance'}));
  await waitFor(()=>expect(listener).toHaveBeenCalled());
  expect((listener.mock.calls[0][0] as CustomEvent).detail).toEqual({section:'appearance'});
  window.removeEventListener('sterling-open-profile',listener);
});

it('exposes the dialog open state to assistive technology and resets it when closed',()=>{
 render(<AccountMenu/>);
 const trigger=screen.getByRole('button',{name:'Menu'});
 expect(trigger).toHaveAttribute('aria-expanded','false');
 fireEvent.click(trigger);
 expect(trigger).toHaveAttribute('aria-expanded','true');
 const dialog=screen.getByRole('dialog',{name:'Account and navigation'});
 expect(trigger.getAttribute('aria-controls')).toBe(dialog.id);
 fireEvent.click(screen.getByRole('button',{name:'Close menu'}));
 expect(trigger).toHaveAttribute('aria-expanded','false');
});

it('opens one shared Account sheet on phones rather than a second native dialog',()=>{
  vi.stubGlobal('matchMedia',vi.fn((query:string)=>({
    matches:query.includes('max-width:900px'),
    addEventListener:vi.fn(),removeEventListener:vi.fn(),
  })));
  const opened=vi.fn();
  window.addEventListener('sterling-open-profile',opened);
  render(<AccountMenu/>);
  const trigger=screen.getByRole('button',{name:'Menu'});
  fireEvent.click(trigger);
  expect(opened).toHaveBeenCalledOnce();
  expect((opened.mock.calls[0][0] as CustomEvent).detail).toEqual({section:'overview'});
  expect(trigger).toHaveAttribute('aria-expanded','true');
  expect(trigger).toHaveAttribute('aria-controls','sterling-profile-dialog');
  expect(screen.queryByRole('dialog',{name:'Account and navigation'})).toBeNull();
  fireEvent(window,new Event('sterling-profile-closed'));
  expect(trigger).toHaveAttribute('aria-expanded','false');
  window.removeEventListener('sterling-open-profile',opened);
});

it('does not accidentally open a second menu for the mobile media player',()=>{
  vi.stubGlobal('matchMedia',vi.fn((query:string)=>({
    matches:query.includes('max-width:900px'),
    addEventListener:vi.fn(),removeEventListener:vi.fn(),
  })));
  const opened=vi.fn();
  window.addEventListener('sterling-open-profile',opened);
  render(<AccountMenu mediaKind="radio"/>);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  expect(screen.getByRole('dialog',{name:'Account and navigation'})).toBeInTheDocument();
  expect(opened).not.toHaveBeenCalled();
  window.removeEventListener('sterling-open-profile',opened);
});
