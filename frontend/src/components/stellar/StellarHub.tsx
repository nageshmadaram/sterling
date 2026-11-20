import {WorkspaceModel,WorkspaceJourney} from './WorkspaceModel';
import {Glyph} from '../../art/glyphs/Glyph';
import type {SessionPolicy} from '../../pages/WorkspaceRouter';
import {WORKSPACE_GLYPHS, WORKSPACE_NAMES, type Workspace} from '../WorkspaceChooser';
import {useSterlingProfile} from '../kite/ProfileMenu';
import {StellarBadge, StellarCard, StellarEmpty} from './StellarUI';
import type {StellarDestination} from './StellarAppShell';

const descriptions: Record<Workspace,string> = {kite:'Portfolio, market research and strategy signals.',radio:'Stations, favourites and your listening queue.',tv:'Live channels, programmes and saved viewing.'};
/** Never describe a service that is not in the current, visibility-filtered grant set. */
export function hubIntroduction(available:readonly Workspace[]):string {
 const kite=available.includes('kite'),radio=available.includes('radio'),tv=available.includes('tv');
 if(kite)return radio||tv
  ? 'Market research and the other services assigned to your account.'
  : 'Your assigned market research workspace.';
 if(radio&&tv)return 'Your listening and viewing, in one considered space.';
 if(radio)return 'Your listening room and saved stations.';
 if(tv)return 'Your channels, programmes and viewing library.';
 return 'Your administrator controls which services are available to this account.';
}
export function StellarHub({session, onNavigate, githubAllowed=false}: {githubAllowed?:boolean;session: SessionPolicy; onNavigate: (next: StellarDestination) => unknown}) {
  const profile = useSterlingProfile();
  const available = (['kite','radio','tv'] as Workspace[]).filter(workspace => session.features[workspace] && session.visibility?.[workspace] !== false);
  const requestable = (['kite','radio','tv'] as Workspace[]).filter(workspace => workspace !== 'kite' && !session.features[workspace] && session.visibility?.[workspace] !== false);
  const name = profile.data?.display_name || profile.data?.username || session.username;
  return <main id="sterling-main" className="st-hub" aria-label="SterlingHQ workspace hub" tabIndex={-1}>
    <header className="st-page-heading sx-hub-hero" data-experience={available.includes('kite')?'connected':'media'}>
      <div className="sx-hub-hero-content">
        <p className="st-eyebrow" style={{textTransform:'none'}}>Your SterlingHQ experience</p>
        <h1>Welcome{name ? `, ${name}` : ' to SterlingHQ'}.</h1>
        <p>{hubIntroduction(available)}</p>
        <span className="sx-hub-availability">{available.length} {available.length===1?'workspace':'workspaces'} available</span>
      </div>
      <StellarBadge dot tone="positive">Signed in</StellarBadge>
    </header>
    <div className="sx-hub-section-heading"><div><span className="sx-hub-section-kicker">EXPLORE</span><h2>Your spaces</h2></div><span>SELECT A WORKSPACE</span></div>
    <div className="st-hub-grid">{available.map(workspace => <StellarCard key={workspace} className={`sx-workspace-card sx-workspace-card--${workspace}`} title={WORKSPACE_NAMES[workspace]} caption={workspace === 'kite' ? 'RESEARCH' : workspace === 'radio' ? 'LISTENING' : 'VIEWING'}><WorkspaceModel workspace={workspace}/><p>{descriptions[workspace]}</p><button type="button" className="st-button st-button-primary" onClick={() => onNavigate(workspace)}>Open {WORKSPACE_NAMES[workspace]}<Glyph name="arrow-right" size={16}/></button><WorkspaceJourney workspace={workspace}/></StellarCard>)}</div>
    {githubAllowed&&<div className="st-hub-tools"><button type="button" className="st-button" onClick={()=>onNavigate('github')}><Glyph name="connect" size={18}/>Open GitHub<span>Pull requests, checks and delivery</span><Glyph name="arrow-right" size={16}/></button></div>}
    {!available.length && <StellarEmpty icon="shield" title="No workspaces assigned"
      detail={session.administrator
        ? 'Use Administration to configure access for your account and other members.'
        : requestable.length
          ? 'Choose a workspace below to request access. Your administrator reviews each request.'
          : 'Your account is signed in. Contact your administrator to request workspace access.'}
      action={session.administrator
        ? <button type="button" className="st-button" onClick={()=>onNavigate('administration')}>Open Administration <Glyph name="arrow-right" size={16}/></button>
        : undefined}/>} 
    {requestable.length > 0 && <StellarCard title="Request workspace access" caption="ADMINISTRATOR APPROVAL REQUIRED"><div className="st-link-rows">{requestable.map(workspace => <button key={workspace} type="button" aria-label={`Request access to ${WORKSPACE_NAMES[workspace]}`} onClick={() => onNavigate(workspace)}><Glyph name={WORKSPACE_GLYPHS[workspace]} size={18}/><span><strong>{WORKSPACE_NAMES[workspace]}</strong><small>Review access and submit a request</small></span><Glyph name="arrow-right" size={15}/></button>)}</div></StellarCard>}
    <p className="sx-hub-account-note">Account preferences, security, help and workspace management are available through the menu and footer.</p>
  </main>;
}
