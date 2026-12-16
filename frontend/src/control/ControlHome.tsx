import type {SessionPolicy} from '../pages/WorkspaceRouter';
import type {StellarDestination} from '../components/stellar/StellarAppShell';
import {Glyph} from '../art/glyphs/Glyph';
import {PageTemplate} from './PageTemplate';
import {Button, Grid} from '../sdl/components';
export function ControlHome({session,onNavigate,githubAllowed}:{session:SessionPolicy;onNavigate:(destination:StellarDestination)=>void;githubAllowed:boolean}) {
  const workspaces=[
    {id:'kite' as const,title:'Trading & research',icon:'chart',text:'Review your account, markets and strategy signals.',action:'Open Trading'},
    {id:'radio' as const,title:'Echo',icon:'radio',text:'Find stations, manage your library and keep listening.',action:'Open Echo'},
    {id:'tv' as const,title:'Space',icon:'tv',text:'Explore channels, your viewing queue and programme guide.',action:'Open Space'},
  ].filter(w=>session.features[w.id]&&session.visibility?.[w.id]!==false);
  return <PageTemplate kind="overview" title="Home" description={`Welcome, ${session.username}. Choose where to continue.`} context="Sterling Control">
    <section className="control-overview-summary" aria-label="Account context"><div><span>Signed in as</span><strong>{session.username}</strong></div><div><span>Access</span><strong>{session.administrator?'Administrator':'Scoped workspace access'}</strong></div><p>{workspaces.some(w=>w.id==='kite')?'Workspace access does not authorize trading. Review account, mode and current restrictions before taking action.':'Only the services assigned to your account are available here.'}</p></section>
    <section aria-labelledby="control-workspaces"><h2 id="control-workspaces">Your workspaces</h2><Grid minItem="wide" className="control-home-grid">{workspaces.map(w=><article className="control-workspace-card" key={w.id}><Glyph name={w.icon} size={24}/><h3>{w.title}</h3><p>{w.text}</p><Button onClick={()=>onNavigate(w.id)}>{w.action}<Glyph name="arrow-right" size={16}/></Button></article>)}</Grid>{!workspaces.length&&<p>{session.administrator
      ? 'No workspaces are assigned. Open People & access to configure permissions.'
      : 'No workspaces are available for this account. Contact your administrator to request access.'}</p>}</section>
    {(githubAllowed||session.administrator)&&<section className="control-home-work" aria-labelledby="control-manage"><h2 id="control-manage">Work & administration</h2>{githubAllowed&&<Button onClick={()=>onNavigate('github')} icon={<Glyph name="connect" size={18}/>}>GitHub delivery</Button>}{session.administrator&&<Button onClick={()=>onNavigate('administration')} icon={<Glyph name="shield" size={18}/>}>People & access</Button>}</section>}
    <footer className="control-home-footer"><span>Search destinations and account settings with</span><kbd>Ctrl / ⌘ K</kbd></footer>
  </PageTemplate>;
}
