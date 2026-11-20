import {canOpenKiteNavigation,useExperienceOptions} from '../store/useExperienceOptions';
import type {NavItem} from '../components/kite/KiteLayout';
import type {SessionPolicy} from '../pages/WorkspaceRouter';
import {STELLAR_MODULES} from '../components/stellar/stellarNavigation';

export const CONTROL_GROUPS = ['Home','Trading','Research','Echo','Space','Work & Delivery','Administration'] as const;
export type ControlGroup = typeof CONTROL_GROUPS[number];
export type ControlDestination = {id:string;label:string;description:string;icon:string;group:ControlGroup;workspace:'home'|'kite'|'radio'|'tv'|'github'|'administration';module?:NavItem;href:string};
const moduleGroups: Record<NavItem,ControlGroup> = {
  dashboard:'Trading',positions:'Trading',orders:'Trading',holdings:'Trading',more:'Trading',
  'options-intelligence':'Research',pcr:'Research',astro:'Research',backtest:'Research',data:'Research',
  'release-tracker':'Work & Delivery','pr-report':'Work & Delivery',todo:'Work & Delivery',changelog:'Work & Delivery',connect:'Trading',help:'Trading',
};
export const CONTROL_DESTINATIONS: readonly ControlDestination[] = [
  {id:'home',label:'Home',description:'Your workspaces and next actions',icon:'home',group:'Home',workspace:'home',href:'/hub'},
  ...STELLAR_MODULES.filter(m=>m.id!=='pr-report'&&m.id!=='release-tracker').map(m=>({id:m.id,label:m.id==='dashboard'?'Trading overview':m.id==='more'?'Account tools':m.label,description:m.description,icon:m.icon,group:moduleGroups[m.id],workspace:'kite' as const,module:m.id,href:`/kite?page=${m.id}`})),
  {id:'radio',label:'Echo',description:'Browse stations, library and listening queue',icon:'radio',group:'Echo',workspace:'radio',href:'/radio'},
  {id:'tv',label:'Space',description:'Browse channels, guide and viewing queue',icon:'tv',group:'Space',workspace:'tv',href:'/tv'},
  {id:'github',label:'Releases',description:'Pull requests, tracking and release controls',icon:'connect',group:'Work & Delivery',workspace:'github',href:'/github'},
  {id:'administration',label:'People & access',description:'Users, scoped grants and service connections',icon:'shield',group:'Administration',workspace:'administration',href:'/administration'},
];
/** Visibility is presentation only; WorkspaceRouter and every server retain admission authority. */
export function controlDestinations(session:SessionPolicy|undefined, githubAllowed:boolean, hidden:readonly string[]=[], order:readonly string[]=[],extendedVersionEnabled=false) {
  if(!session)return [];
  const rank=(d:ControlDestination)=>{const n=order.indexOf(d.id);return n<0?order.length:n;};
  return CONTROL_DESTINATIONS.filter(d=>d.workspace==='home' || (d.workspace==='administration' ? session.administrator : d.workspace==='github' ? githubAllowed : session.features[d.workspace] && session.visibility?.[d.workspace]!==false))
    .filter(d=>!d.module || (!hidden.includes(d.module)&&(extendedVersionEnabled||d.module!=='options-intelligence'))).sort((a,b)=>rank(a)-rank(b));
}
/** Preserve former local destinations as aliases to a single resource page with local tabs. */
export function canonicalResearchDestination(module:string, tab?:string|null) {
  if(module==='more' && tab==='backtest')return {module:'backtest' as NavItem,tab:'legacy'};
  if(module==='more' && tab==='data')return {module:'data' as NavItem,tab:'market'};
  return {module:module as NavItem,tab:tab||undefined};
}
export function readControlPage(search=window.location.search):NavItem|undefined {
  const p=new URLSearchParams(search);
  const id=p.get('page');
  const next=STELLAR_MODULES.some(m=>m.id===id)?canonicalResearchDestination(id!,p.get('tab')).module:undefined;
  return next&&canOpenKiteNavigation(next,useExperienceOptions.getState().options)?next:undefined;
}
