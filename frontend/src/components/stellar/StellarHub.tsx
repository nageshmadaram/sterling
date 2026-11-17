import {WorkspaceModel,WorkspaceJourney} from './WorkspaceModel';
import {Glyph} from '../../art/glyphs/Glyph';
import type {SessionPolicy} from '../../pages/WorkspaceRouter';
import {WORKSPACE_GLYPHS, WORKSPACE_NAMES, type Workspace} from '../WorkspaceChooser';
import {useSterlingProfile} from '../kite/ProfileMenu';
import {StellarBadge, StellarCard, StellarEmpty} from './StellarUI';
import type {StellarDestination} from './StellarAppShell';

const tierNames:Record<string,string>={
 administrator:'Administrator','sterling_pro_plus':'Sterling Pro+','sterling_pro':'Sterling Pro',
 'sterling_basic':'Sterling Basic',suspended:'Suspended',custom:'Custom / restricted',
};
const descriptions: Record<Workspace,string> = {kite:'Portfolio, market research and execution tools.',radio:'Stations, your listening library and playback controls.',tv:'Live channels, your programme guide and saved content.'};
export function StellarHub({session, onNavigate, githubAllowed=false}: {githubAllowed?:boolean;session: SessionPolicy; onNavigate: (next: StellarDestination) => unknown}) {
  const profile = useSterlingProfile();
  const available = (['kite','radio','tv'] as Workspace[]).filter(workspace => session.features[workspace] && session.visibility?.[workspace] !== false);
  const requestable = (['kite','radio','tv'] as Workspace[]).filter(workspace => workspace !== 'kite' && !session.features[workspace] && session.visibility?.[workspace] !== false);
  const name = profile.data?.display_name || profile.data?.username || session.username;
  return <main id="sterling-main" className="st-hub" aria-label="Sterling workspace hub" tabIndex={-1}>
    <header className="st-page-heading"><div><p className="st-eyebrow">YOUR CONNECTED WORKSPACE</p><h1>Welcome{name ? `, ${name}` : ' to Sterling'}.</h1><p>Choose where you want to work.</p></div><StellarBadge dot tone="positive">Signed in</StellarBadge></header>
    <p className="st-hub-account">{tierNames[session.account_type||'']||'Access managed by your administrator'}</p>
    <div className="st-hub-grid">{available.map(workspace => <StellarCard key={workspace} title={WORKSPACE_NAMES[workspace]} caption={workspace === 'kite' ? 'TRADING & RESEARCH' : workspace === 'radio' ? 'LISTENING' : 'VIEWING'}><WorkspaceModel workspace={workspace}/><p>{descriptions[workspace]}</p><button type="button" className="st-button st-button-primary" onClick={() => onNavigate(workspace)}>Open {WORKSPACE_NAMES[workspace]}<Glyph name="arrow-right" size={16}/></button><WorkspaceJourney workspace={workspace}/></StellarCard>)}</div>
    {githubAllowed&&<div className="st-hub-tools"><button type="button" className="st-button" onClick={()=>onNavigate('github')}><Glyph name="connect" size={18}/>Open GitHub<span>Pull requests, checks and delivery</span><Glyph name="arrow-right" size={16}/></button></div>}
    {!available.length && <StellarEmpty icon="shield" title="No workspaces assigned" detail={requestable.length ? 'Choose a workspace below to request access. Your administrator reviews each request.' : 'Your account is signed in. Contact your administrator to request workspace access.'}/>}
    {requestable.length > 0 && <StellarCard title="Request workspace access" caption="ADMINISTRATOR APPROVAL REQUIRED"><div className="st-link-rows">{requestable.map(workspace => <button key={workspace} type="button" aria-label={`Request access to ${WORKSPACE_NAMES[workspace]}`} onClick={() => onNavigate(workspace)}><Glyph name={WORKSPACE_GLYPHS[workspace]} size={18}/><span><strong>{WORKSPACE_NAMES[workspace]}</strong><small>Review access and submit a request</small></span><Glyph name="arrow-right" size={15}/></button>)}</div></StellarCard>}
    <div className="st-hub-secondary"><StellarCard title="Your account" caption="IDENTITY & PREFERENCES"><div className="st-link-rows">{[{title:'Profile',detail:'Your name and profile picture',section:'profile',icon:'user'},{title:'Appearance',detail:'Themes, typography and motion',section:'appearance',icon:'sun'},{title:'Security & sessions',detail:'Your sign-in and connected devices',section:'security',icon:'shield'}].map(item => <button type="button" key={item.section} onClick={() => window.dispatchEvent(new CustomEvent('sterling-open-profile',{detail:{section:item.section}}))}><Glyph name={item.icon} size={18}/><span><strong>{item.title}</strong><small>{item.detail}</small></span><Glyph name="arrow-right" size={15}/></button>)}</div></StellarCard><StellarCard title={session.administrator ? 'Administration' : 'Workspace access'} caption="PERMISSIONS"><p>{session.administrator ? 'Manage people, workspace grants and service connections from one directory.' : 'Your administrator controls which workspaces and settings are available to this account.'}</p><StellarBadge>{session.administrator ? 'Administrator access' : `${available.length} granted workspaces`}</StellarBadge>{session.administrator && <button type="button" className="st-button" onClick={() => onNavigate('administration')}>Open administration<Glyph name="arrow-right" size={16}/></button>}</StellarCard></div>
  </main>;
}
