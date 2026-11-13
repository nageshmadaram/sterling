import {PullRequestReportPane} from '../components/kite/PullRequestReportPane';
import '../styles/githubWorkspace.css';
/** Scoped delivery reports; never mounts the trading runtime. */
export default function GitHubWorkspace(){
 return <main id="sterling-main" className="github-workspace" tabIndex={-1} aria-label="GitHub delivery workspace">
  <header><span>DEVELOPMENT</span><h1>GitHub</h1><p>Pull requests, checks and where your app is running.</p></header>
  <PullRequestReportPane/>
 </main>;
}
