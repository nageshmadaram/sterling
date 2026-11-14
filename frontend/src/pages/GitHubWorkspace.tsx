import {PageHeader} from '../control/PageTemplate';
import {useAppearance} from '../appearance/store';
import {isControlPreset} from '../styles/controlTheme';
import {PullRequestReportPane} from '../components/kite/PullRequestReportPane';
import '../styles/githubWorkspace.css';
/** Scoped delivery reports; never mounts the trading runtime. */
export default function GitHubWorkspace(){
 const control=useAppearance(s=>isControlPreset(s.settings.preset));
 return <main id="sterling-main" className="github-workspace" tabIndex={-1} aria-label="GitHub delivery workspace">
  {control ? <PageHeader title="GitHub delivery" description="Review pull requests, checks and where your app is running." context="Work & Delivery"/> : <header><span>DEVELOPMENT</span><h1>GitHub</h1><p>Pull requests, checks and where your app is running.</p></header>}
  <PullRequestReportPane/>
 </main>;
}
