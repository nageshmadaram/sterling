import {GitHubConnection} from '../kite/DeliveryFlowView';
type Person={id:string;username:string;active:boolean};
export function AssignedGitHub({person,onAccess}:{person:Person;currentUserId?:string;onAccess?:()=>void}){
 return <article className="admin-connection"><h3>{person.username} · GitHub viewing access</h3>
  <p>This user uses the admin-managed connection. No personal Client ID, GitHub account or sign-in is needed. Enable Integration settings → Visible in this user’s access settings to permit PR and CI viewing. Configuration and merging remain admin-only.</p>
  {onAccess&&<button type="button" className="bac-btn" onClick={onAccess}>Open this user’s access settings</button>}
 </article>;
}
export function GitHubConnections(_props:{users:Person[];currentUserId?:string}){
 return <section className="admin-wide"><h2>GitHub connection</h2><GitHubConnection/></section>;
}
