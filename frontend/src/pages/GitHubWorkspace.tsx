import {ReleasesWorkspace} from '../components/kite/ReleasesWorkspace';
import '../styles/githubWorkspace.css';

/** Canonical single destination for PRs, tracker, GitHub setup and release controls. */
export default function GitHubWorkspace({onBack,kiteAllowed=false}:{onBack?:()=>void;kiteAllowed?:boolean}={}){
 return <main id="sterling-main" className="github-workspace" tabIndex={-1} aria-label="Releases workspace">
  <ReleasesWorkspace onBack={onBack} kiteAllowed={kiteAllowed}/>
 </main>;
}
