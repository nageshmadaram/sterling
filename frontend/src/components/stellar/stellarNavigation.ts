import {NAV_OPTIONS,useExperienceOptions} from '../../store/useExperienceOptions';
import type {NavItem} from '../kite/KiteLayout';

export const STELLAR_NAV_GROUPS = ['Trading','Research','System'] as const;
export type StellarNavGroup = typeof STELLAR_NAV_GROUPS[number];
export const STELLAR_MODULES: Array<{id: NavItem; label: string; icon: string; group: StellarNavGroup; description: string}> = [
  {id:'dashboard',label:'Overview',icon:'dashboard',group:'Trading',description:'Account balances, portfolio and market overview'},
  {id:'positions',label:'Positions',icon:'activity',group:'Trading',description:'Open positions and protection'},
  {id:'orders',label:'Orders',icon:'list',group:'Trading',description:'Orders, trades, baskets and GTT'},
  {id:'holdings',label:'Holdings',icon:'holdings',group:'Trading',description:'Portfolio holdings and performance'},
  {id:'options-intelligence',label:'Options Intelligence',icon:'chart',group:'Research',description:'All F&O instruments, option-chain open interest and strike analysis'},
  {id:'pcr',label:'PCR analytics',icon:'chart',group:'Research',description:'Put-call ratio and strike distribution'},
  {id:'astro',label:'Astrology',icon:'sparkles',group:'Research',description:'Market cycles and timing research'},
  {id:'backtest',label:'Backtest',icon:'replay',group:'Research',description:'Historical strategy validation'},
  {id:'more',label:'Markets',icon:'layers',group:'Research',description:'Funds, alerts, operations and price rules'},
  {id:'data',label:'Data',icon:'data',group:'System',description:'Market data and historical storage'},
  {id:'pr-report',label:'Releases',icon:'pr-report',group:'System',description:'Repository checks and delivery'},
  {id:'release-tracker',label:'Release Tracker',icon:'pr-report',group:'System',description:'Current heads, CI diagnostics and fail-closed release evidence'},
  {id:'todo',label:'To-do',icon:'check',group:'System',description:'Planned, active and completed work'},
  {id:'changelog',label:'Release notes',icon:'release-notes',group:'System',description:'Current build and published history'},
  {id:'connect',label:'Settings',icon:'settings',group:'System',description:'Account, connections and configuration'},
  {id:'help',label:'Help',icon:'help',group:'System',description:'Operator documentation'},
];
export function stellarModules(hidden: readonly string[], order?: readonly string[],extendedVersionEnabled=false) {
  const modules = STELLAR_MODULES.filter(module => module.id!=='release-tracker' && !hidden.includes(module.id) && (extendedVersionEnabled||module.id!=='options-intelligence'));
  return order ? modules.sort((a,b) => {
    const index = (id:string) => order.includes(id) ? order.indexOf(id) : order.length;
    return index(a.id) - index(b.id);
  }) : modules;
}
export function stellarModule(id: string) {
  return STELLAR_MODULES.find(module => module.id === id);
}
export function moduleLabel(id: string) {
  return STELLAR_MODULES.find(module => module.id === id)?.label || NAV_OPTIONS.find(([key]) => key === id)?.[1] || 'Overview';
}
export function openStellarModule(id: NavItem) {
  if(id==='options-intelligence'&&!useExperienceOptions.getState().options.extendedVersionEnabled)return;
  resetStellarView();
  window.dispatchEvent(new CustomEvent('kite-nav-click', {detail:id}));
}
// Kept outside React so sidebar, search and notification navigation agree.
function resetStellarView() {
  window.dispatchEvent(new CustomEvent('stellar-workbench-view', {detail:'overview'}));
}
