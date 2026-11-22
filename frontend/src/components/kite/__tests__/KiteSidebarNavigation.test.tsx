import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {KiteSidebarNavigation} from '../KiteSidebarNavigation';
import {DEFAULT_EXPERIENCE_OPTIONS,normalizeExperienceOptions,useExperienceOptions} from '../../../store/useExperienceOptions';

beforeEach(()=>useExperienceOptions.setState({options:DEFAULT_EXPERIENCE_OPTIONS}));
afterEach(()=>{cleanup();useExperienceOptions.setState({options:DEFAULT_EXPERIENCE_OPTIONS});});
const callbacks=()=>({onNavigate:vi.fn(),onOpenSearch:vi.fn(),onOpenLayout:vi.fn()});

it('delegates page selection and keeps the actual page selected until its owner accepts navigation',()=>{
  const actions=callbacks();
  actions.onNavigate.mockReturnValue(false);
  render(<KiteSidebarNavigation activeNav="positions" {...actions}/>);
  // A pinned destination remains selectable without opening a duplicate Trading row.
  fireEvent.click(screen.getByRole('button',{name:'Pinned Orders'}));
  expect(actions.onNavigate).toHaveBeenCalledWith('orders');
  expect(screen.getByRole('button',{name:'Pinned Positions'})).toHaveAttribute('aria-current','page');
  expect(screen.getByRole('button',{name:'Pinned Orders'})).not.toHaveAttribute('aria-current');
});

it('honors unchecked destinations in the existing left navigation without changing groups',()=>{
  useExperienceOptions.setState({options:normalizeExperienceOptions({
    navOrder:['help','positions','pcr','orders'],navHidden:['astro','holdings'],
  })});
  const {container}=render(<KiteSidebarNavigation activeNav="positions" {...callbacks()}/>);
  const groups=[...container.querySelectorAll('details')];
  const getGroup=(label:string)=>groups.find(group=>group.querySelector('summary')?.textContent===label)!;
  const trading=getGroup('Trading'),research=getGroup('Research'),system=getGroup('System');
  expect(trading).toBeTruthy();
  expect(research).toBeTruthy();
  expect(system).toBeTruthy();
  expect(system.open).toBe(false);
  const pages=(node:Element)=>[...node.querySelectorAll('.stellar-workflow-items button')].map(button=>button.textContent);
  // Saved ordering remains inside the original collapsible groups.
  expect(pages(system).slice(0,3)).toEqual(['Help','Release notes','To-do']);
  // Pinned destinations do not reappear in regular groups.
  expect(screen.getByRole('button',{name:'Pinned Positions'})).toBeInTheDocument();
  expect(screen.getByRole('button',{name:'Pinned PCR'})).toBeInTheDocument();
  expect(screen.getByRole('button',{name:'Pinned Orders'})).toBeInTheDocument();
  expect(pages(trading)).not.toContain('Positions');
  expect(pages(research)).not.toContain('PCR');
  expect(screen.queryByRole('button',{name:'Pinned Holdings'})).toBeNull();
  expect(pages(trading)).toContain('Markets');
  expect(pages(research)).not.toContain('Astrology');
  expect(pages(system)).toContain('Settings');
});

it('retains Trading / Research / System and reorders within the Trading group',()=>{
  useExperienceOptions.setState({options:normalizeExperienceOptions({
    navOrder:['help','orders','positions','pcr'],pinnedNavigation:[],
  })});
  const {container}=render(<KiteSidebarNavigation activeNav="orders" {...callbacks()}/>);
  const headings=[...container.querySelectorAll('details > summary')].map(node=>node.textContent);
  expect(headings).toEqual(['Trading','Research','System']);
  const trading=container.querySelector('details')!;
  const pages=[...trading.querySelectorAll('.stellar-workflow-items button')].map(button=>button.textContent);
  expect(pages.indexOf('Orders')).toBeLessThan(pages.indexOf('Positions'));
});

it('reveals the active research group after navigation through another control',async()=>{
  const actions=callbacks();
  const {container,rerender}=render(<KiteSidebarNavigation activeNav="dashboard" {...actions}/>);
  const research=[...container.querySelectorAll('details')].find(node=>node.querySelector('summary')?.textContent==='Research')!;
  expect(research.open).toBe(false);
  const groups=[...container.querySelectorAll('details')];
  expect(groups.find(group=>group.querySelector('summary')?.textContent==='Pinned')?.open).toBe(true);
  expect(groups.filter(group=>group.querySelector('summary')?.textContent!=='Pinned')
    .every(group=>group.open===false)).toBe(true);
  rerender(<KiteSidebarNavigation activeNav="astro" {...actions}/>);
  await waitFor(()=>expect(research.open).toBe(true));
  expect(screen.getByRole('button',{name:'Astrology'})).toHaveAttribute('aria-current','page');
});

it('removes hidden pinned rows without changing saved pin preferences',()=>{
  useExperienceOptions.setState({options:normalizeExperienceOptions({
    pinnedNavigation:['orders','positions'],navHidden:['orders'],
  })});
  const {container}=render(<KiteSidebarNavigation activeNav="dashboard" {...callbacks()}/>);
  const pinned=[...container.querySelectorAll('details')].find(
    group=>group.querySelector('summary')?.textContent==='Pinned',
  )!;
  expect(pinned.open).toBe(true);
  expect(pinned.querySelectorAll('button')).toHaveLength(1);
  expect(screen.queryByRole('button',{name:'Pinned Orders'})).toBeNull();
  expect(useExperienceOptions.getState().options.pinnedNavigation).toContain('orders');
  const trading=[...container.querySelectorAll('details')].find(
    group=>group.querySelector('summary')?.textContent==='Trading',
  )!;
  expect(trading.open).toBe(false);
});

it('does not dismiss the application drawer when navigation rejects unsaved changes',()=>{
  const actions=callbacks();
  actions.onNavigate.mockReturnValue(false);
  const host=document.createElement('div');
  host.id='sterling-kite-navigation';
  document.body.append(host);
  const dismissed=vi.fn();
  host.addEventListener('sterling-sidebar-action',dismissed);
  try {
    render(<KiteSidebarNavigation activeNav="dashboard" {...actions}/>);
    fireEvent.click(screen.getByRole('button',{name:'Pinned Positions'}));
    expect(actions.onNavigate).toHaveBeenCalledWith('positions');
    expect(dismissed).not.toHaveBeenCalled();
    actions.onNavigate.mockReturnValue(true);
    fireEvent.click(screen.getByRole('button',{name:'Pinned Orders'}));
    expect(dismissed).toHaveBeenCalledOnce();
  } finally {
    host.remove();
  }
});

it('renders each pinned destination only once across all workflow groups',()=>{
  const {container}=render(<KiteSidebarNavigation activeNav="dashboard" {...callbacks()}/>);
  const labels=[...container.querySelectorAll('.stellar-workflow-items button')].map(button=>button.textContent?.trim());
  for(const value of ['Positions','Dashboard','PCR','Orders','Holdings']){
    expect(labels.filter(label=>label===value)).toHaveLength(1);
  }
});

it('keeps search and layout connected when the terminal is mounted without an app sidebar',()=>{
  const actions=callbacks();
  render(<KiteSidebarNavigation activeNav="dashboard" {...actions}/>);
  fireEvent.click(screen.getByRole('button',{name:'Search and commands'}));
  fireEvent.click(screen.getByRole('button',{name:'Customize workspace'}));
  expect(actions.onOpenSearch).toHaveBeenCalledOnce();
  expect(actions.onOpenLayout).toHaveBeenCalledOnce();
});
