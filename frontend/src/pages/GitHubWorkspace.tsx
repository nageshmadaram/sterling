import {ReleasesWorkspace} from '../components/kite/ReleasesWorkspace';
import '../styles/githubWorkspace.css';

/** Canonical single destination for PRs, tracker, GitHub setup and release controls. */
export default function GitHubWorkspace({onBack,onHome,showBreadcrumb=false,kiteAllowed=false}:{onBack?:()=>void;onHome?:()=>void;showBreadcrumb?:boolean;kiteAllowed?:boolean}={}){
 return <main id="sterling-main" className="github-workspace" tabIndex={-1} aria-label="Releases workspace">
  <ReleasesWorkspace onBack={onBack} onHome={onHome} showBreadcrumb={showBreadcrumb} kiteAllowed={kiteAllowed}/>
 </main>;
}
