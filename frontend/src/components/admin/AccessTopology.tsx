import {useId,useState} from 'react';
import {isAccountTier,type AccountTier,type TierFilter} from '../../types/accountTier';
import './AccessTopology.css';

/**
 * A read-only, keyboard-operable representation of the actual account
 * directory. It never grants access or derives capabilities from a tier label.
 * User actions change only the Administration page's display filter.
 */
export type TopologyUser={
 id:string;role:'admin'|'user';active:boolean;tier?:AccountTier|null;
 features:{kite:boolean;radio:boolean;tv:boolean};
};
const catalog:ReadonlyArray<{id:AccountTier;title:string;caption:string;symbol:string;perimeter:string}>= [
 {id:'basic',title:'Sterling Basic',caption:'Echo radio + Space TV',symbol:'◉',perimeter:'Media only'},
 {id:'pro',title:'Sterling Pro',caption:'Administrator-approved access',symbol:'◇',perimeter:'Scoped access'},
 {id:'pro_plus',title:'Sterling Pro+',caption:'Explicit edit grants where allowed',symbol:'✧',perimeter:'Delegated editing'},
];
function count(users:TopologyUser[],tier:TierFilter) {
 return users.filter(u=>u.role!=='admin'&&(tier==='unknown'?!isAccountTier(u.tier):u.tier===tier)).length;
}
export function AccessTopology({users,selected,onSelect}:{
 users:TopologyUser[];selected:TierFilter;onSelect:(value:TierFilter)=>void;
}){
 const titleId=useId();
 const [depth,setDepth]=useState(true);
 const activeAdmin=users.filter(u=>u.role==='admin'&&u.active).length;
 const unknown=count(users,'unknown');
 const known=users.filter(u=>u.role==='user'&&isAccountTier(u.tier)).length;
 const active=users.filter(u=>u.role==='user'&&u.active).length;
 return <section className="access-topology" aria-labelledby={titleId}>
  <div className="access-topology-intro">
   <div><span className="access-topology-eyebrow">IDENTITY / ENTITLEMENTS / CONFIGURATION</span>
    <h2 id={titleId}>Access architecture</h2>
    <p>Explore account tiers and effective workspace grants. Tier membership does not authorize a trade, secret reveal, release or deployment.</p>
   </div>
   <div className="access-topology-tools">
    <button type="button" aria-pressed={depth} onClick={()=>setDepth(x=>!x)}>{depth?'Flatten view':'Explore depth'}</button>
    <button type="button" aria-pressed={selected==='all'} onClick={()=>onSelect('all')}>All accounts</button>
   </div>
  </div>
  <div className="access-topology-grid" data-depth={depth}>
   <div className="access-topology-orbit" aria-hidden="true">
    <div className="access-topology-orbit-ring ring-outer"/>
    <div className="access-topology-orbit-ring ring-inner"/>
    <div className="access-topology-orbit-core"><span>STERLING</span><strong>{activeAdmin}</strong><small>Active administrators observed</small></div>
    <div className="access-topology-orbit-beacon beacon-basic">B</div>
    <div className="access-topology-orbit-beacon beacon-pro">P</div>
    <div className="access-topology-orbit-beacon beacon-plus">P+</div>
   </div>
   <div className="access-topology-selection">
    <div className="access-topology-primary"><span>Authority root</span><strong>{activeAdmin===1?'Single active admin':activeAdmin===0?'Admin not observed':'Multiple admins observed'}</strong>
     <small>Admin identity is managed by the server singleton invariant; visual controls cannot create another.</small></div>
    <div className="access-topology-tiers">
     {catalog.map(item=><button type="button" key={item.id} className="access-topology-tier"
       data-selected={selected===item.id} aria-pressed={selected===item.id} onClick={()=>onSelect(item.id)}>
      <span className="access-topology-tier-symbol" aria-hidden="true">{item.symbol}</span>
      <span className="access-topology-tier-copy"><strong>{item.title}</strong><small>{item.caption}</small><em>{item.perimeter}</em></span>
      <span className="access-topology-tier-value">{count(users,item.id)}</span>
     </button>)}
    </div>
    {unknown>0&&<button type="button" className="access-topology-unknown" aria-pressed={selected==='unknown'} onClick={()=>onSelect('unknown')}>
     {unknown} account{unknown===1?'':'s'} without authoritative tier metadata — inspect or update the matching backend; do not infer a tier.
    </button>}
   </div>
  </div>
  <div className="access-topology-foot">
   <div><strong>{known}</strong><span>Tier-classified users</span></div>
   <div><strong>{active}</strong><span>Active Sterling user logins</span></div>
   <div><strong>{users.filter(u=>u.role==='user'&&u.active&&u.features.kite).length}</strong><span>Reported Kite grants (not trading approval)</span></div>
   <div><strong>{users.filter(u=>u.role==='user'&&u.active&&u.features.radio&&u.features.tv).length}</strong><span>Echo + Space grants</span></div>
  </div>
  <p className="access-topology-caution">The diagram is informational. Actual access is enforced on the backend per identity, workspace, action, resource and policy revision; unknown states remain unknown.</p>
 </section>;
}
