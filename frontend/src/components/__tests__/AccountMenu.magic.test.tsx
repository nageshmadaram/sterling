import {beforeEach,afterEach,it,expect,vi} from 'vitest';
import {render,screen,fireEvent,cleanup,waitFor} from '@testing-library/react';
import {AccountMenu} from '../AccountMenu';
import {useAppearance,DEFAULT_APPEARANCE} from '../../appearance/store';
import {useStore} from '../../store/useStore';
const profileFixture=vi.hoisted(()=>({photo:''}));
vi.mock('../kite/ProfileMenu',()=>({useSterlingProfile:()=>({data:{username:'Member',photo:profileFixture.photo}})}));
vi.mock('../dimensional/DimensionalDrawingViewer',()=>({default:({onClose}:{onClose:()=>void})=><div role="dialog" aria-label="Dimensional drawings"><button onClick={onClose}>Close dimensional drawings</button></div>}));
beforeEach(()=>{
  profileFixture.photo='';
  HTMLDialogElement.prototype.showModal=function(){this.setAttribute('open','');};
  HTMLDialogElement.prototype.close=function(){this.removeAttribute('open');};
  vi.stubGlobal('matchMedia',vi.fn((query:string)=>({
    matches:query.includes('min-width: 1024px'),
    addEventListener:vi.fn(),removeEventListener:vi.fn(),
  })));
});
afterEach(()=>{cleanup();vi.unstubAllGlobals();useAppearance.getState().replace(DEFAULT_APPEARANCE);useStore.getState().setTheme('light');});

// Home, Administration, TV and Radio render AccountMenu without showEurope.
it.each([undefined,'tv','radio'] as const)('offers Magic outside KITE (mediaKind=%s) while Europe stays KITE-only',mediaKind=>{
  render(<AccountMenu mediaKind={mediaKind}/>);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  expect(screen.queryByRole('button',{name:/Europe/})).toBeNull();
  const magic=screen.getByRole('button',{name:'Magic'});
  expect(magic).toHaveAttribute('aria-pressed','false');
  fireEvent.click(magic);
  expect(useAppearance.getState().settings).toMatchObject({preset:'magic',base:'light',accent:''});
  expect(useStore.getState().theme).toBe('light');
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  expect(screen.getByRole('button',{name:'Magic'})).toHaveAttribute('aria-pressed','true');
  expect(screen.getByRole('button',{name:'Light'})).toHaveAttribute('aria-pressed','false');
});

it('returns from Magic Dark to classic Dark without leaving the preset selected',()=>{
  render(<AccountMenu/>);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  fireEvent.click(screen.getByRole('button',{name:'Magic Dark'}));
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  fireEvent.click(screen.getByRole('button',{name:'Dark'}));
  expect(useAppearance.getState().settings.preset).toBe('');
  expect(screen.getByRole('button',{name:'Dark'})).toHaveAttribute('aria-pressed','true');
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

it('keeps dimensional drawings available outside Radio and TV',async()=>{
  render(<AccountMenu/>);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  fireEvent.click(screen.getByRole('button',{name:'Open dimensional drawings'}));
  const menu=document.querySelector<HTMLDialogElement>('dialog.account-menu');
  expect(menu).not.toBeNull();
  expect(menu).toHaveAttribute('aria-label','Account and navigation');
  expect(menu).not.toHaveAttribute('open');
  await waitFor(()=>expect(screen.getByRole('dialog',{name:'Dimensional drawings'})).toBeInTheDocument());
  fireEvent.click(screen.getByRole('button',{name:'Close dimensional drawings'}));
  await waitFor(()=>expect(screen.queryByRole('dialog',{name:'Dimensional drawings'})).toBeNull());
});

it.each(['tv','radio'] as const)('hides the dimensional drawing action from %s account menu', mediaKind=>{
  render(<AccountMenu mediaKind={mediaKind}/>);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  expect(screen.queryByRole('button',{name:'Open dimensional drawings'})).toBeNull();
  expect(screen.getByRole('button',{name:'Profile & security'})).toBeInTheDocument();
  expect(screen.getByRole('button',{name:'Switch workspace'})).toBeInTheDocument();
  expect(screen.queryByRole('dialog',{name:'Dimensional drawings'})).toBeNull();
});

it('hides the drawing action on non-desktop devices even outside Radio and TV',()=>{
  vi.stubGlobal('matchMedia',vi.fn(()=>({
    matches:false,addEventListener:vi.fn(),removeEventListener:vi.fn(),
  })));
  render(<AccountMenu/>);
  fireEvent.click(screen.getByRole('button',{name:'Menu'}));
  expect(screen.queryByRole('button',{name:'Open dimensional drawings'})).toBeNull();
  expect(screen.queryByRole('dialog',{name:'Dimensional drawings'})).toBeNull();
  expect(screen.getByRole('button',{name:'Profile & security'})).toBeInTheDocument();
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
