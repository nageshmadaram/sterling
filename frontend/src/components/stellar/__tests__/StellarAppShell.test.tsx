import {act,cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {useEffect,useState} from 'react';
import {StellarAppShell,type StellarDestination} from '../StellarAppShell';
import {useStellarPreferences} from '../stellarPreferences';
import {DEFAULT_APPEARANCE,useAppearance} from '../../../appearance/store';
import {useExperienceOptions,DEFAULT_EXPERIENCE_OPTIONS} from '../../../store/useExperienceOptions';
import {useKiteSettings} from '../../../store/useKiteSettings';
import {useStore} from '../../../store/useStore';
import type {SessionPolicy} from '../../../pages/WorkspaceRouter';

vi.mock('../../AccountMenu',()=>({AccountMenu:()=> <button type="button">Account menu</button>}));
const policy:SessionPolicy={user_id:'qa',username:'QA',role:'user',administrator:false,features:{kite:true,radio:true,tv:false},visibility:{kite:true,radio:true,tv:false},policy_revision:1};
beforeEach(()=>{
  localStorage.clear();sessionStorage.clear();useStellarPreferences.setState({collapsed:false,expandedGroups:{Trading:true,Research:true,System:false},density:'comfortable',view:'overview',research:true,researchTab:'signals',terminal:false});
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:'stellar',base:'light'});useStore.getState().setTheme('light');
  useExperienceOptions.setState({options:{...DEFAULT_EXPERIENCE_OPTIONS}});
  Element.prototype.scrollIntoView=vi.fn();
});
afterEach(()=>{cleanup();vi.restoreAllMocks();vi.unstubAllGlobals();});
function shell(options:Partial<React.ComponentProps<typeof StellarAppShell>>={}) {
  return <StellarAppShell current="kite" session={policy} allowed verifiedAt={Date.now()} onNavigate={()=>true} onChoose={()=>{}} {...options}><main id="sterling-main">Domain content</main></StellarAppShell>;
}
it('keeps PCR breadcrumbs inside its desk while retaining clickable Home on other pages',()=>{
  const previous=useKiteSettings.getState().defaultSection;
  useKiteSettings.setState({defaultSection:'pcr'});
  try {
    render(shell());
    // PCR Desk owns its own route; the persistent header must not duplicate it.
    expect(screen.queryByRole('navigation',{name:'Breadcrumb'})).toBeNull();
    expect(screen.getByRole('button',{name:'Collapse navigation'})).toBeInTheDocument();
    const modules=screen.getByRole('navigation',{name:'Arc modules'});
    fireEvent.click(within(modules).getByRole('button',{name:'Positions'}));
    // The standalone shell fixture has no WorkspaceRouter: explicitly
    // simulate the domain's authoritative navigation acknowledgement.
    act(()=>window.dispatchEvent(new CustomEvent('kite-page-changed',{detail:'positions'})));
    const trail=screen.getByRole('navigation',{name:'Breadcrumb'});
    expect(within(trail).getByRole('button',{name:'Home'})).toBeInTheDocument();
    fireEvent.click(within(trail).getByRole('button',{name:'Home'}));
    act(()=>window.dispatchEvent(new CustomEvent('kite-page-changed',{detail:'pcr'})));
    expect(screen.queryByRole('navigation',{name:'Breadcrumb'})).toBeNull();
  } finally {
    cleanup();
    useKiteSettings.setState({defaultSection:previous});
  }
});
it('replaces the legacy hierarchy only when enabled and preserves child state across theme changes',async()=>{
  const unmount=vi.fn();
  function Domain(){const [value,setValue]=useState('Draft');useEffect(()=>()=>unmount(),[]);return <input aria-label="Domain draft" value={value} onChange={event=>setValue(event.target.value)}/>;}
  const props={current:'kite',session:policy,allowed:true,verifiedAt:Date.now(),onNavigate:()=>true,onChoose:()=>{}};
  const view=render(<StellarAppShell {...props}><Domain/></StellarAppShell>);
  fireEvent.change(screen.getByLabelText('Domain draft'),{target:{value:'Unsaved order research'}});
  expect(document.querySelector('.stellar-app')).not.toBeNull();expect(document.querySelector('.workspace-shell,.term-root,.kw-pane')).toBeNull();
  view.rerender(<StellarAppShell {...props} enabled={false} legacyHeader={<header>Ordinary header</header>}><Domain/></StellarAppShell>);
  expect(document.querySelector('.stellar-app')).toBeNull();expect(screen.getByText('Ordinary header')).toBeInTheDocument();expect(screen.getByLabelText('Domain draft')).toHaveValue('Unsaved order research');expect(unmount).not.toHaveBeenCalled();
});
it('filters sidebar and palette destinations using current grants and visibility',async()=>{
  render(shell({session:{...policy,features:{kite:false,radio:true,tv:true},visibility:{kite:false,radio:true,tv:false}},allowed:false}));
  expect(screen.queryByRole('navigation',{name:'Accessible workspaces'})).toBeNull();
  expect(screen.queryByRole('navigation',{name:'Arc modules'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Open command palette'}));
  expect(screen.getByRole('listbox')).not.toHaveTextContent('PCR analytics');expect(screen.getByRole('listbox')).not.toHaveTextContent('Administration');
});
it('supports Ctrl+K, filtering, arrow selection, Enter and Escape focus restoration',async()=>{
  const navigate=vi.fn((_:StellarDestination)=>true);render(shell({onNavigate:navigate}));
  const trigger=screen.getByRole('button',{name:'Open command palette'});trigger.focus();fireEvent.keyDown(window,{key:'k',ctrlKey:true});
  const input=await screen.findByRole('combobox',{name:'Search SterlingHQ'});expect(input).toHaveFocus();
  fireEvent.change(input,{target:{value:'nonesuch'}});expect(screen.getByText('No matching commands')).toBeInTheDocument();
  fireEvent.change(input,{target:{value:'Echo'}});fireEvent.keyDown(input,{key:'Enter'});
  await waitFor(()=>expect(navigate).toHaveBeenCalledWith('radio'));
  act(()=>trigger.focus());fireEvent.keyDown(window,{key:'k',metaKey:true});await screen.findByRole('combobox');fireEvent.keyDown(document,{key:'Escape'});
  expect(screen.queryByRole('dialog',{name:'SterlingHQ command palette'})).toBeNull();expect(trigger).toHaveFocus();
});
it('honors hidden pages in Stellar groups and pinned links while retaining visible order',()=>{
  useExperienceOptions.setState({options:{...DEFAULT_EXPERIENCE_OPTIONS,navHidden:['astro','holdings'],navOrder:['positions','orders','dashboard',...DEFAULT_EXPERIENCE_OPTIONS.navOrder.filter(id=>!['positions','orders','dashboard'].includes(id))]}});
  render(shell());const modules=screen.getByRole('navigation',{name:'Arc modules'});
  const trading=within(modules).getByRole('group',{name:'Trading modules'});
  expect(within(trading).getAllByRole('button').slice(0,3).map(button=>button.textContent)).toEqual(['Positions','Orders','Overview']);
  expect(within(modules).queryByRole('button',{name:'Holdings'})).toBeNull();
  expect(within(modules).queryByRole('button',{name:'Astrology'})).toBeNull();
  const pins=screen.getByRole('navigation',{name:'Pinned navigation'});
  expect(within(pins).queryByRole('button',{name:'Holdings'})).toBeNull();
  expect(within(pins).getByRole('button',{name:'Positions'})).toBeInTheDocument();
});

it('offers direct granted workspaces and no duplicate chooser inside the sidebar',()=>{
  const navigate=vi.fn(()=>true);render(shell({onNavigate:navigate}));
  const sidebar=screen.getByRole('complementary',{name:'SterlingHQ navigation'});
  const workspaces=within(sidebar).getByRole('navigation',{name:'SterlingHQ workspaces'});
  expect(within(workspaces).getByRole('button',{name:'Workspaces'})).toHaveAttribute('aria-expanded','true');
  expect(within(workspaces).getByRole('button',{name:'Arc'})).toBeInTheDocument();
  expect(within(workspaces).getByRole('button',{name:'Echo'})).toBeInTheDocument();
  expect(within(workspaces).queryByRole('button',{name:'Space'})).toBeNull();
  expect(within(sidebar).queryByRole('button',{name:'Choose workspace'})).toBeNull();
  expect(within(sidebar).getByRole('navigation',{name:'Arc modules'})).toBeInTheDocument();
  expect(within(sidebar).getByRole('navigation',{name:'Pinned navigation'})).toBeInTheDocument();
  fireEvent.click(within(workspaces).getByRole('button',{name:'Echo'}));
  expect(navigate).toHaveBeenCalledWith('radio');
});

it('starts System collapsed and independently collapses groups without hiding commands',()=>{
  render(shell());
  const nav=screen.getByRole('navigation',{name:'Arc modules'});
  const trading=within(nav).getByRole('button',{name:'Trading'});
  const research=within(nav).getByRole('button',{name:'Research'});
  const system=within(nav).getByRole('button',{name:'System'});
  expect(trading).toHaveAttribute('aria-expanded','true');expect(research).toHaveAttribute('aria-expanded','true');expect(system).toHaveAttribute('aria-expanded','false');
  expect(document.getElementById(system.getAttribute('aria-controls')!)).toHaveAttribute('hidden');
  expect(within(nav).queryByRole('button',{name:'Settings'})).toBeNull();
  fireEvent.click(system);expect(within(nav).getByRole('button',{name:'Settings'})).toBeVisible();
  fireEvent.click(trading);expect(within(nav).queryByRole('button',{name:'Positions'})).toBeNull();
  expect(within(nav).getByRole('button',{name:'PCR analytics'})).toBeVisible();
  fireEvent.click(research);expect(within(nav).queryByRole('button',{name:'PCR analytics'})).toBeNull();
  expect(useAppearance.getState().settings.workbench!.expandedGroups).toEqual({Trading:false,Research:false,System:true});
  fireEvent.click(system);expect(within(nav).queryByRole('button',{name:'Settings'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Open command palette'}));
  fireEvent.change(screen.getByRole('combobox'),{target:{value:'Settings'}});
  expect(screen.getByRole('option',{name:/Settings/})).toBeInTheDocument();
});
it('does not install Stellar keyboard navigation in ordinary themes',()=>{
  render(shell({enabled:false}));fireEvent.keyDown(window,{key:'k',ctrlKey:true});
  expect(screen.queryByRole('dialog',{name:'SterlingHQ command palette'})).toBeNull();expect(screen.queryByRole('navigation',{name:'Arc modules'})).toBeNull();
});

it('traps phone drawer focus, dismisses with Escape and restores its trigger',()=>{
  vi.stubGlobal('matchMedia',(query:string)=>({matches:query.includes('max-width: 960px'),media:query,onchange:null,addEventListener:()=>{},removeEventListener:()=>{},addListener:()=>{},removeListener:()=>{},dispatchEvent:()=>true}));
  render(shell());
  const trigger=screen.getByRole('button',{name:'Open navigation'});trigger.focus();fireEvent.click(trigger);
  const drawer=screen.getByRole('dialog',{name:'SterlingHQ navigation'});
  const close=within(drawer).getByRole('button',{name:'Close navigation'});
  const last=within(drawer).getAllByRole('button').at(-1)!;
  expect(close).toHaveFocus();expect(screen.getByTestId('stellar-app-shell')).toHaveAttribute('inert');
  fireEvent.keyDown(document,{key:'Tab',shiftKey:true});expect(last).toHaveFocus();
  fireEvent.keyDown(document,{key:'Tab'});expect(close).toHaveFocus();
  fireEvent.keyDown(document,{key:'Escape'});expect(screen.queryByRole('dialog',{name:'SterlingHQ navigation'})).toBeNull();expect(trigger).toHaveFocus();
  expect(screen.getByTestId('stellar-app-shell')).not.toHaveAttribute('inert');
});

it('uses the mobile hierarchy trigger and SterlingHQ wordmark without replacing the accepted breadcrumbs',()=>{
  vi.stubGlobal('matchMedia',(query:string)=>({
    matches:query.includes('max-width: 960px'),media:query,
    addEventListener:()=>{},removeEventListener:()=>{},
    addListener:()=>{},removeListener:()=>{},dispatchEvent:()=>true,
  }));
  const choose=vi.fn();
  render(shell({onChoose:choose}));
  expect(screen.getByRole('navigation',{name:'Breadcrumb'})).toBeInTheDocument();
  const trigger=screen.getByRole('button',{name:'Open navigation'});
  const menuIcon=trigger.querySelector('.sg-glyph--nav-breadcrumb');
  expect(menuIcon).not.toBeNull();
  expect(menuIcon?.querySelectorAll('path[fill="currentColor"]')).toHaveLength(4);
  expect(screen.getByText('SterlingHQ',{selector:'.st-header-brand-text'})).toBeVisible();
  expect(choose).not.toHaveBeenCalled();
  fireEvent.click(trigger);
  expect(screen.getByRole('button',{name:'Close navigation'})).toBeInTheDocument();
});

it('renders desktop navigation trigger before branding and never repeats account links in the left sidebar',()=>{
  render(shell());
  const header=screen.getByRole('banner');
  const trigger=within(header).getByRole('button',{name:'Collapse navigation'});
  const brand=header.querySelector('.st-header-brand-text');
  expect(trigger).toBeVisible();
  expect(brand).toHaveTextContent('SterlingHQ');
  expect(trigger.compareDocumentPosition(brand!)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  const sidebar=screen.getByRole('complementary',{name:'SterlingHQ navigation'});
  expect(sidebar).toHaveTextContent('SterlingHQ');
  for(const label of ['Account & appearance','Appearance Studio','Profile & account','Navigation & shortcuts']){
    expect(within(sidebar).queryByRole('button',{name:label})).toBeNull();
  }
  fireEvent.click(trigger);
  expect(screen.getByRole('button',{name:'Expand navigation'})).toBeVisible();
});

it('keeps desktop navigation separate from account actions and preserves wordmark order',()=>{
  render(shell());
  const header=screen.getByRole('banner');
  const trigger=within(header).getByRole('button',{name:'Collapse navigation'});
  const brand=header.querySelector('.st-header-brand-text');
  expect(trigger).toBeVisible();
  expect(brand).toHaveTextContent('SterlingHQ');
  expect(trigger.compareDocumentPosition(brand!)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  const sidebar=screen.getByRole('complementary',{name:'SterlingHQ navigation'});
  expect(sidebar).toHaveTextContent('SterlingHQ');
  for(const label of ['Account & appearance','Appearance Studio','Profile & account','Navigation & shortcuts']){
    expect(within(sidebar).queryByRole('button',{name:label})).toBeNull();
  }
  fireEvent.click(trigger);
  expect(screen.getByRole('button',{name:'Expand navigation'})).toBeVisible();
});

it('accepts command shortcuts only from the currently authorized media frame',()=>{
  render(<StellarAppShell current="radio" session={policy} allowed verifiedAt={Date.now()} onNavigate={()=>true} onChoose={()=>{}}><iframe data-testid="sterling-radio-frame" title="Media fixture"/></StellarAppShell>);
  fireEvent(window,new MessageEvent('message',{source:window,data:{type:'sterling.media.command-palette'}}));
  expect(screen.queryByRole('dialog',{name:'SterlingHQ command palette'})).toBeNull();
  const frame=screen.getByTitle('Media fixture') as HTMLIFrameElement;
  fireEvent(window,new MessageEvent('message',{source:frame.contentWindow,data:{type:'sterling.media.command-palette'}}));
  expect(screen.getByRole('dialog',{name:'SterlingHQ command palette'})).toBeInTheDocument();
});


it('LightV2 opens a hierarchy drawer, preserves Light and filters workspace access',()=>{
  vi.stubGlobal('matchMedia',(query:string)=>({matches:false,media:query,onchange:null,addEventListener:()=>{},removeEventListener:()=>{},addListener:()=>{},removeListener:()=>{},dispatchEvent:()=>true}));
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:'lightv2',base:'light'});
  const navigate=vi.fn(()=>true);
  render(shell({onNavigate:navigate}));
  expect(screen.getByTestId('stellar-app-shell')).toHaveAttribute('data-light-v2','true');
  expect(screen.queryByRole('complementary',{name:'SterlingHQ navigation'})).toBeNull();
  const trigger=screen.getByRole('button',{name:'Open navigation'});
  expect(trigger.querySelector('.sg-glyph--nav-breadcrumb')).not.toBeNull();
  fireEvent.click(trigger);
  const drawer=screen.getByRole('dialog',{name:'SterlingHQ navigation'});
  const workspaces=within(drawer).getByRole('navigation',{name:'SterlingHQ workspaces'});
  const group=within(workspaces).getByRole('button',{name:'Workspaces'});
  expect(group).toHaveAttribute('aria-expanded','true');
  expect(within(workspaces).getByRole('button',{name:'Arc'})).toHaveAttribute('aria-current','page');
  expect(within(workspaces).getByRole('button',{name:'Echo'})).toBeVisible();
  expect(within(workspaces).queryByRole('button',{name:'Space'})).toBeNull();
  expect(within(workspaces).queryByRole('button',{name:'Administration'})).toBeNull();
  fireEvent.click(group);
  expect(group).toHaveAttribute('aria-expanded','false');
  expect(within(workspaces).queryByRole('button',{name:'Echo'})).toBeNull();
  fireEvent.click(group);
  fireEvent.click(within(workspaces).getByRole('button',{name:'Echo'}));
  expect(navigate).toHaveBeenCalledWith('radio');
  expect(screen.queryByRole('dialog',{name:'SterlingHQ navigation'})).toBeNull();
});


it('LightV2 keeps the drawer open when an unsaved draft rejects a workspace change',()=>{
  vi.stubGlobal('matchMedia',(query:string)=>({matches:false,media:query,onchange:null,addEventListener:()=>{},removeEventListener:()=>{},addListener:()=>{},removeListener:()=>{},dispatchEvent:()=>true}));
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:'lightv2',base:'light'});
  const navigate=vi.fn(()=>false);
  render(shell({onNavigate:navigate}));
  fireEvent.click(screen.getByRole('button',{name:'Open navigation'}));
  const drawer=screen.getByRole('dialog',{name:'SterlingHQ navigation'});
  const workspaceNav=within(drawer).getByRole('navigation',{name:'SterlingHQ workspaces'});
  expect(within(workspaceNav).getByRole('button',{name:'Workspaces'})).toHaveAttribute('aria-expanded','true');
  fireEvent.click(within(drawer).getByRole('button',{name:'Echo'}));
  expect(navigate).toHaveBeenCalledWith('radio');
  expect(screen.getByRole('dialog',{name:'SterlingHQ navigation'})).toBeInTheDocument();
  expect(within(drawer).getByRole('button',{name:'Arc'})).toHaveAttribute('aria-current','page');
});

it('LightV2 highlights only the current workspace, not an inactive Kite module',()=>{
  vi.stubGlobal('matchMedia',(query:string)=>({matches:false,media:query,onchange:null,addEventListener:()=>{},removeEventListener:()=>{},addListener:()=>{},removeListener:()=>{},dispatchEvent:()=>true}));
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:'lightv2',base:'light'});
  render(shell({current:'radio'}));
  fireEvent.click(screen.getByRole('button',{name:'Open navigation'}));
  const drawer=screen.getByRole('dialog',{name:'SterlingHQ navigation'});
  const workspaceNav=within(drawer).getByRole('navigation',{name:'SterlingHQ workspaces'});
  expect(within(workspaceNav).getByRole('button',{name:'Workspaces'})).toHaveAttribute('aria-expanded','true');
  expect(within(drawer).getByRole('button',{name:'Echo'})).toHaveAttribute('aria-current','page');
  // Echo/Space intentionally show workspace destinations, not Arc trading modules.
  expect(within(drawer).queryByRole('navigation',{name:'Arc modules'})).toBeNull();
  expect(within(drawer).queryByRole('navigation',{name:'Pinned navigation'})).toBeNull();
});


it('LightV2 retains the Kite rail tools inside the collapsible System drawer',()=>{
  vi.stubGlobal('matchMedia',(query:string)=>({matches:false,media:query,onchange:null,addEventListener:()=>{},removeEventListener:()=>{},addListener:()=>{},removeListener:()=>{},dispatchEvent:()=>true}));
  useAppearance.getState().replace({...DEFAULT_APPEARANCE,preset:'lightv2',base:'light'});
  render(shell());
  fireEvent.click(screen.getByRole('button',{name:'Open navigation'}));
  const drawer=screen.getByRole('dialog',{name:'SterlingHQ navigation'});
  const modules=within(drawer).getByRole('navigation',{name:'Arc modules'});
  fireEvent.click(within(modules).getByRole('button',{name:'System'}));
  const layout=within(modules).getByRole('button',{name:'Customize layout'});
  expect(within(modules).getByRole('button',{name:'Broker account & session'})).toBeVisible();
  const onCustomize=vi.fn();
  window.addEventListener('sterling-kite-customize-layout',onCustomize);
  fireEvent.click(layout);
  expect(onCustomize).toHaveBeenCalledOnce();
  expect(screen.queryByRole('dialog',{name:'SterlingHQ navigation'})).toBeNull();
  window.removeEventListener('sterling-kite-customize-layout',onCustomize);
});

it('keeps the mobile wordmark and breadcrumb in independent header regions',()=>{
  vi.stubGlobal('matchMedia',(query:string)=>({
    matches:query.includes('max-width: 960px'),media:query,
    addEventListener:()=>{},removeEventListener:()=>{},
    addListener:()=>{},removeListener:()=>{},dispatchEvent:()=>true,
  }));
  const choose=vi.fn();
  render(shell({current:'radio',onChoose:choose}));
  const header=document.querySelector('.st-command-header') as HTMLElement;
  expect(header).not.toBeNull();
  const brand=within(header).getByRole('button',{name:'SterlingHQ choose workspace'});
  const route=within(header).getByRole('navigation',{name:'Breadcrumb'});
  expect(brand).toHaveClass('st-header-brand-text');
  expect(brand.parentElement).toBe(header);
  expect(route.parentElement).toHaveClass('st-breadcrumb');
  expect(route.parentElement?.parentElement).toBe(header);
  expect(route.querySelector('.sg-glyph--home')).not.toBeNull();
  expect(route.querySelectorAll('.sg-glyph--chevron-right')).toHaveLength(1);
  expect(within(route).getByRole('button',{name:'Home'})).toBeVisible();
  expect(within(route).getByText('Echo')).toHaveAttribute('aria-current','page');
  fireEvent.click(brand);
  expect(choose).toHaveBeenCalledOnce();
});

it('keeps Arc modules out of Echo and Space navigation while exposing granted workspaces',()=>{
  for(const current of ['radio','tv']){
    const view=render(shell({current}));
    const sidebar=screen.getByRole('complementary',{name:'SterlingHQ navigation'});
    expect(within(sidebar).getByRole('navigation',{name:'SterlingHQ workspaces'})).toBeInTheDocument();
    expect(within(sidebar).queryByRole('navigation',{name:'Arc modules'})).toBeNull();
    expect(within(sidebar).queryByRole('navigation',{name:'Pinned navigation'})).toBeNull();
    view.unmount();
  }
});

it('offers Echo and Space contextual destinations while keeping Arc modules out of media',()=>{
  for(const [current,navName,entry,action,value] of [
    ['radio','Echo · Radio destinations','Explore stations','explore',undefined],
    ['tv','Space · TV destinations','Programme guide','section','guide'],
  ] as const){
    const policyForMedia={...policy,features:{kite:true,radio:true,tv:true},visibility:{kite:true,radio:true,tv:true}};
    const view=render(shell({current,session:policyForMedia}));
    const sidebar=screen.getByRole('complementary',{name:'SterlingHQ navigation'});
    expect(within(sidebar).queryByRole('navigation',{name:'Arc modules'})).toBeNull();
    const section=within(sidebar).getByRole('navigation',{name:navName});
    const sent:unknown[]=[];
    const handler=(event:Event)=>sent.push((event as CustomEvent).detail);
    window.addEventListener(`sterling-${current}-command`,handler);
    fireEvent.click(within(section).getByRole('button',{name:entry}));
    expect(sent).toEqual([{action,...(value?{value}:{})}]);
    window.removeEventListener(`sterling-${current}-command`,handler);
    view.unmount();
  }
});
