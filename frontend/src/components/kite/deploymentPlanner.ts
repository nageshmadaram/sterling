/** Source-only deployment plan. It never changes the server or starts a job. */
export type DeploymentSettings={
 source:'main'|'compatible';
 releaseBranch:string;
 expectedSha:string;
 ci:'advisory'|'required';
 publicCheck:'best-effort'|'required';
 updates:'pinned'|'auto';
 notify:'on'|'off';
 action:'plan'|'deploy';
};
export type PrSummary={number:number;title:string;draft:boolean;state?:'open'|'merged';head_sha:string};
export const RELEASE_DEFAULTS:DeploymentSettings={
 source:'main',releaseBranch:'',expectedSha:'',ci:'advisory',
 publicCheck:'best-effort',updates:'pinned',notify:'on',action:'plan',
};
const SHA=/^[a-f0-9]{40}$/;
const BRANCH=/^release\/[A-Za-z0-9][A-Za-z0-9._/-]{0,150}$/;
const partSafe=(branch:string)=>branch.split('/').every(p=>p!==''&&p!=='.'&&p!=='..');
export function safeReleaseBranch(value:string):boolean{
 return BRANCH.test(value)&&partSafe(value);
}
export function commandTarget(settings:DeploymentSettings){
 return settings.source==='main'?'origin/main':
  safeReleaseBranch(settings.releaseBranch)?
   'refs/remotes/origin/'+settings.releaseBranch:'';
}
export function canGenerateDeployment(settings:DeploymentSettings,selectedPr:PrSummary|null):string|null{
 const ref=commandTarget(settings);
 if(!ref)return 'Choose a valid release/... branch before generating a command.';
 if(settings.expectedSha&&!SHA.test(settings.expectedSha))return 'Expected commit must contain exactly 40 hexadecimal characters.';
 if(settings.updates==='auto'&&settings.source!=='main')return 'Automatic tracking is supported only for origin/main.';
 if(settings.action==='deploy'&&selectedPr&&selectedPr.state!=='merged')
  return 'This PR is not merged. Inspect it, or select a separately authorized compatible release.';
 return null;
}
/** Fetch the audited operator from its tested immutable PR commit; a
 * frontend-only release can be deployed while newer main is incompatible.
 * Only the authorized Ubuntu operator executes commands. */
export function releaseCommand(settings:DeploymentSettings,selectedPr:PrSummary|null){
 const reason=canGenerateDeployment(settings,selectedPr);
 if(reason)return {command:'',reason};
 const ref=commandTarget(settings);
 const expected=settings.expectedSha?' --sha '+settings.expectedSha:'';
 const args=settings.action+' --ref '+ref+expected+' --ci '+settings.ci+
  ' --public '+settings.publicCheck+' --updates '+settings.updates+
  ' --notify '+settings.notify+(settings.action==='deploy'?' --yes':'');
 const command=[
  '(',
  'cd "$HOME/Sterling" &&',
  'git fetch --no-tags origin refs/heads/feat/fair-deployment-pr-console-20261119:refs/remotes/origin/feat/fair-deployment-pr-console-20261119 &&',
  'git merge-base --is-ancestor 5aa49eb639524d4c648a8a6c3bd4bb8e80491790 refs/remotes/origin/feat/fair-deployment-pr-console-20261119 &&',
  'RUNNER="$(mktemp "$HOME/Sterling/scripts/.release-v2-XXXXXXXX.py")" &&',
  "trap 'rm -f -- \"$RUNNER\"' EXIT &&",
  'git show 5aa49eb639524d4c648a8a6c3bd4bb8e80491790:scripts/sterling_release.py > "$RUNNER" &&',
  'test "$(git hash-object "$RUNNER")" = "$(git rev-parse 5aa49eb639524d4c648a8a6c3bd4bb8e80491790:scripts/sterling_release.py)" &&',
  'python3 "$RUNNER" '+args,
  ')',
 ].join('\n');
 return {command,reason:null};
}
