import './GitHubSetupHelp.css';

export const validGitHubClientId=(value:string)=>/^Iv(?:1\.|23)[A-Za-z0-9]{6,100}$/.test(value.trim());
export function gitHubSetupError(error:unknown,fallback:string){
 const detail=error instanceof Error?error.message.trim():'';
 return detail&&detail.length<=400?fallback+' '+detail:fallback;
}

/** Setup is owned by the designated SterlingHQ administrator. */
export function GitHubSetupHelp({audience='admin'}:{audience?:'admin'|'user'}){
 if(audience==='user')return <p>GitHub is managed by your SterlingHQ administrator. You do not need a GitHub account or a separate sign-in to view permitted repository information.</p>;
 return <div className="github-setup-help">
  <h4>Set up once as the repository owner</h4>
  <p>The repository owner registers and installs one App. The designated SterlingHQ admin saves it here and controls viewing access. Users do not register or sign in to GitHub.</p>
  <div className="github-setup-links">
   <a href="https://github.com/settings/apps/new" target="_blank" rel="noopener noreferrer">Register a GitHub App ↗</a>
   <a href="https://github.com/settings/apps" target="_blank" rel="noopener noreferrer">Manage existing GitHub Apps ↗</a>
  </div>
  <details><summary>Registration and installation checklist</summary><ol>
   <li>Sign in to GitHub as nageshmadaram. Register a GitHub App with a unique name, or open your existing App.</li>
   <li>Set Homepage URL to <a href="https://github.com/nageshmadaram" target="_blank" rel="noopener noreferrer">https://github.com/nageshmadaram</a>. Leave Callback URL and Setup URL empty. A fixed Cloudflare URL is not needed.</li>
   <li>Turn off webhooks and “Request user authorization during installation”. Device Flow is not needed for this admin-managed connection.</li>
   <li>Repository permissions: Contents: Read and write; Pull requests, Actions, Checks, Commit statuses and Administration: Read-only. Metadata read access is automatic. Reading uses read-only tokens; merging uses a separate Contents write token. GitHub branch rules still apply.</li>
   <li>Limit installation to your account. Choose Install App → nageshmadaram → Only select repositories → sterling. Approve updated permissions if reusing an App.</li>
   <li>In App settings, copy the public Client ID starting Iv1. or Iv23. Under Private keys, choose Generate a private key and download the PEM file. Do not share the key in chat.</li>
   <li>Here, enter the Client ID, choose that PEM file and click Test &amp; save shared connection. SterlingHQ tests access before replacing a working connection and renews access automatically.</li>
   <li>Under Users → Access → GitHub &amp; integrations, enable Allow GitHub viewing. Readers can open the GitHub reports page without Kite access or their own GitHub sign-in. Configuration and merging stay admin-only.</li>
  </ol><p>GitHub records merges as App actions. SterlingHQ records the requesting admin in its audit history. Disconnect removes SterlingHQ’s saved App key; uninstall the App or revoke its key on GitHub to revoke access there too.</p></details>
 </div>;
}
