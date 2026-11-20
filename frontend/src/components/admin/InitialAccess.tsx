import type {ConfigurationAction,ConfigurationGrant,ConfigurationSection} from '../../hooks/useConfigurationCapabilities';
export type InitialAccess = {
  features: {kite:boolean;radio:boolean;tv:boolean};
  visibility: {kite:boolean;radio:boolean;tv:boolean};
  configuration: Record<ConfigurationSection,{visible:boolean;grants:ConfigurationGrant[]}>;
};
export const newAccess=():InitialAccess=>({features:{kite:false,radio:false,tv:false},visibility:{kite:true,radio:true,tv:true},configuration:{brokers:{visible:false,grants:[]},telegram:{visible:false,grants:[]},integrations:{visible:false,grants:[]},releases:{visible:false,grants:[]}}});
/**
 * Account types are a presentation and grant template, NOT a new JWT role.
 * The only privileged identity remains the singleton designated administrator.
 * All authorization continues through the server's durable feature and
 * configuration policies. A preset never authorizes broker order routing.
 */
export type SterlingTier='basic'|'pro'|'pro-plus';
export const TIER_LABELS:Record<SterlingTier,string>={
 basic:'SterlingHQ Basic',pro:'SterlingHQ Pro','pro-plus':'SterlingHQ Pro+',
};
export const TIER_DETAILS:Record<SterlingTier,string>={
 basic:'Echo radio and Space television only. No Kite or configuration editing.',
 pro:'Kite research and available workspaces, with no delegated configuration changes.',
 'pro-plus':'Kite and media, plus explicitly scoped editing of owned broker settings and alert recipients.',
};
export function presetForTier(tier:SterlingTier):InitialAccess {
 const base=newAccess();
 if(tier==='basic')return {
  ...base,features:{kite:false,radio:true,tv:true},
  visibility:{kite:false,radio:true,tv:true},
 };
 if(tier==='pro')return {...base,features:{kite:true,radio:true,tv:true}};
 return {
  ...base,features:{kite:true,radio:true,tv:true},
  configuration:{
   ...base.configuration,
   brokers:{visible:true,grants:[
    {action:'create',resource_id:'own',expires_at_ms:null},
    {action:'update',resource_id:'own',expires_at_ms:null},
   ]},
   telegram:{visible:true,grants:[
    {action:'recipients',resource_id:'own',expires_at_ms:null},
    {action:'test',resource_id:'own',expires_at_ms:null},
   ]},
  },
 };
}
export type TierObserved='Administrator'|'SterlingHQ Basic'|'SterlingHQ Pro'|'SterlingHQ Pro+'|'Custom / restricted'|'Suspended';
export function observedTier(
 account:{role:'admin'|'user';active:boolean;features:{kite:boolean;radio:boolean;tv:boolean}},
 canEdit:boolean,
):TierObserved {
 if(account.role==='admin')return 'Administrator';
 if(!account.active)return 'Suspended';
 const {kite,radio,tv}=account.features;
 if(!kite&&!canEdit&&radio&&tv)return 'SterlingHQ Basic';
 if(kite&&radio&&tv&&canEdit)return 'SterlingHQ Pro+';
 if(kite&&radio&&tv&&!canEdit)return 'SterlingHQ Pro';
 return 'Custom / restricted';
}
export function hasDelegatedEditing(configuration:Record<string,{visible:boolean;grants:{action:string;resource_id:string;expires_at_ms:number|null}[]}>|undefined, now=Date.now()):boolean {
 if(!configuration)return false;
 return Object.values(configuration).some(section=>section.visible&&section.grants.some(grant=>
  ['create','update','recipients'].includes(grant.action)&&
  grant.resource_id.length>0&&!['*','global','shared'].includes(grant.resource_id)&&
  (grant.expires_at_ms===null||grant.expires_at_ms>now)));
}
const labels={brokers:'Broker settings',telegram:'Telegram settings',integrations:'Integration settings',releases:'Release Control'};
const actions:Record<ConfigurationSection,ConfigurationAction[]>={brokers:['create','update'],telegram:['recipients','test'],integrations:['create','update','test'],releases:['refresh']};
const actionLabels={create:'Add connections',update:'Edit own connections',test:'Test connections',recipients:'Manage alert recipients',merge:'Merge GitHub PRs',reveal:'Reveal secrets',refresh:'Request safe release fetch'};
export function InitialAccessFields({value,onChange}:{value:InitialAccess;onChange:(next:InitialAccess)=>void}){
  return <div className="admin-initial-access">
    <fieldset><legend>Workspaces</legend><p>Grant access independently from showing each workspace in the chooser. Hidden workspaces cannot be requested by this user.</p>
      <div className="admin-workspace-access-head"><strong>Workspace</strong><span>Allow access</span><span>Show in menu</span></div>
      <div className="admin-workspace-access-grid">{(['kite','radio','tv'] as const).map(feature=><div className="admin-workspace-access-row" key={feature}>
        <strong>{feature==='kite'?'Kite · trading':feature==='tv'?'Space · TV':'Echo · radio'}</strong>
        <label><input type="checkbox" aria-label={`Allow ${feature} access`} checked={value.features[feature]} onChange={e=>onChange({...value,features:{...value.features,[feature]:e.target.checked}})}/><span className="admin-sr-only">Allow access</span></label>
        <label><input type="checkbox" aria-label={`Show ${feature} in workspace chooser`} checked={value.visibility[feature]} onChange={e=>onChange({...value,visibility:{...value.visibility,[feature]:e.target.checked}})}/><span className="admin-sr-only">Show in menu</span></label>
      </div>)}</div>
    </fieldset>
    <fieldset><legend>Settings permissions</legend><p>Settings access is separate from workspace access. Permissions apply to this user’s own connections.</p>
      {(['brokers','telegram','integrations','releases'] as const).map(section=>{
        const policy=value.configuration[section];
        const update=(next:typeof policy)=>onChange({...value,configuration:{...value.configuration,[section]:next}});
        return <section className="admin-initial-section" key={section}><label><input type="checkbox" checked={policy.visible} onChange={e=>update({visible:e.target.checked,grants:e.target.checked?policy.grants:[]})}/>{labels[section]}</label>
          {policy.visible&&<div className="admin-action-options">{actions[section].map(action=><label key={action}><input type="checkbox" checked={policy.grants.some(g=>g.action===action)} onChange={e=>update({...policy,grants:e.target.checked?[...policy.grants,{action,resource_id:'own',expires_at_ms:null}]:policy.grants.filter(g=>g.action!==action)})}/>{actionLabels[action]}</label>)}</div>}
        </section>;
      })}
    </fieldset>
  </div>;
}
