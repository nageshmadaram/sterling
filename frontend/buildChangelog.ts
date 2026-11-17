/** Pure release-log parser; Node process execution is owned by vite.config.ts. */

export type ReleaseArea = 'TV & Radio'|'Trading'|'Workspace'|'Accounts'|'Infrastructure'|'General';
export type ReleaseNote = {
  sha:string; title:string; date:string; branch:'main'; sourceBranch?:string; pr:number|null; issues?:number[];
  area:ReleaseArea; category:'Feature'|'Fix'|'Improvement'|'Maintenance';
  summary:string; changes:string[]; media:{alt:string;url:string}[];
  /** Optional, author-written notes carried in the saved Git commit body. */
  userSummary?:string; userDetails?:string[]; userImpact?:string;
};
export type ReleaseHistory = {
  schema:1; buildSha:string; version:string; builtAt:string;
  branch:'main'; historyComplete:boolean; historySource:'first-parent-git'|'partial-git'|'build-only';
  entries:ReleaseNote[];
};
const SHA=/^[a-f0-9]{40}$/i;
const skip=/^(?:co-authored-by|signed-off-by|reviewed-by|cherry-picked-from|merge-commit):/i;
function cleanLine(line:string):string {
  return line.replace(/[\u0000-\u001f\u007f-\u009f]/g,' ').replace(/\s+/g,' ').trim().slice(0,280);
}
function meta(subject:string):{area:ReleaseArea;category:ReleaseNote['category']} {
  const prefix=/^(feat|fix|perf|refactor|docs|test|build|ci|chore|style)(?:\(([^)]{1,50})\))?:/i.exec(subject);
  const kind=prefix?.[1]?.toLowerCase();
  const scope=(prefix?.[2]||'')+' '+subject;
  const area:ReleaseArea=/\b(tv|radio|media|iptv|player|epg)\b/i.test(scope)?'TV & Radio'
    :/\b(trad|kite|order|signal|risk|snapback|supertrend|gamma|ema|market|backtest|portfolio)\w*/i.test(scope)?'Trading'
    :/\b(auth|account|login|profile|user|security)\w*/i.test(scope)?'Accounts'
    :/\b(deploy|release|host|build|ci|infra|tunnel|database|db)\w*/i.test(scope)?'Infrastructure'
    :/\b(mobile|theme|nav|layout|ui|workspace|setting|terminal|design|sdl|menu|loader|refresh|icons8|notification|footer|chrome)\w*/i.test(scope)?'Workspace':'General';
  return {area,category:kind==='feat'?'Feature':kind==='fix'?'Fix':kind==='perf'||kind==='refactor'||kind==='style'?'Improvement':'Maintenance'};
}
function releaseFields(body:string) {
  const raw=body.split(/\r?\n/).map(line=>line.trim());
  const read=(label:string)=>raw.find(line=>line.toLowerCase().startsWith(label.toLowerCase()+':'))?.slice(label.length+1).trim()||'';
  // Authors may repeat "User detail:" up to four times to give readers
  // concrete changes. This is read only from the committed history, never
  // from unauthenticated network content or guessed platform/device labels.
  const userDetails=raw.filter(line=>/^User detail\s*:/i.test(line))
    .map(line=>cleanLine(line.replace(/^User detail\s*:\s*/i,'')))
    .filter(Boolean).slice(0,4);
  const userSummary=cleanLine(read('User summary'));
  const userImpact=cleanLine(read('Why it matters'));
  return {
    ...(userSummary?{userSummary}:{}),
    ...(userDetails.length?{userDetails}:{}),
    ...(userImpact?{userImpact}:{}),
  };
}
/** Bullet items from a commit body, with hard-wrapped continuation lines joined back on. */
function bulletItems(body:string):string[] {
  const items:string[]=[];
  let open=false;
  for(const line of body.split(/\r?\n/)){
    const bullet=/^\s*(?:[-*] |\d+[.)] )(.*)$/.exec(line);
    if(bullet){items.push(bullet[1].trim());open=true;continue;}
    // An indented, non-empty line right under a bullet continues it.
    if(open&&/^\s+\S/.test(line)){items[items.length-1]+=' '+line.trim();continue;}
    open=false;
  }
  return items;
}
export function parseReleaseLog(raw:string):ReleaseNote[] {
  const seen=new Set<string>();
  const entries:ReleaseNote[]=[];
  for(const record of raw.split('\x1e')){
    const parts=record.replace(/^\n+/,'').split('\x1f');
    if(parts.length<4)continue;
    const [sha,date,rawTitle,...rest]=parts;
    if(!SHA.test(sha)||seen.has(sha)||!/^\d{4}-\d{2}-\d{2}T/.test(date))continue;
    seen.add(sha);
    const originalTitle=cleanLine(rawTitle)||'Untitled commit';
    const body=rest.join('\x1f');
    const prMatch=/(?:\(#(\d+)\)|Merge pull request #(\d+)\b)/i.exec(originalTitle);
    const pr=prMatch?Number(prMatch[1]||prMatch[2]):null;
    const issues=[...body.matchAll(/\b(?:fix(?:e[sd])?|close[sd]?|resolve[sd]?|refs?)\s+#(\d+)\b/gi)]
      .map(match=>Number(match[1])).filter(n=>Number.isSafeInteger(n)&&n>0&&n!==pr);
    const merge=/^Merge pull request #\d+ from [^/\s]+\/(\S+)/i.exec(originalTitle);
    const sourceBranch=merge?.[1]?.slice(0,160);
    const authored=releaseFields(body);
    const mergeSummary=authored.userSummary || body.split(/\r?\n/).map(cleanLine).find(line=>line&&!line.startsWith('*')&&!line.startsWith('-'));
    const title=merge&&mergeSummary?`${mergeSummary} (#${pr})`:originalTitle;
    const stripped=title.replace(/\s*\(#\d+\)\s*$/,'').trim();
    const lines=bulletItems(body).map(cleanLine).filter(line=>line&&!skip.test(line)).slice(0,12);
    const summary=cleanLine(stripped)||title;
    const changes=lines.length?Array.from(new Set(lines)):[summary];
    const media:ReleaseNote['media']=[];
    const images=/!\[([^\]]{0,90})\]\((https:\/\/[^\s)]+\.(?:png|jpe?g|webp|gif)(?:\?[^\s)]*)?)\)/gi;
    for(const match of body.matchAll(images)){
      if(media.length>=4)break;
      try{
        const u=new URL(match[2]);
        if(!['github.com','user-images.githubusercontent.com','raw.githubusercontent.com','githubusercontent.com'].includes(u.hostname))continue;
        media.push({alt:cleanLine(match[1])||'Release screenshot',url:u.toString()});
      }catch{/* Ignore malformed attachments. */}
    }
    entries.push({sha:sha.toLowerCase(),title,summary,date,branch:'main',
      ...(sourceBranch?{sourceBranch}:{}),pr,issues:[...new Set(issues)].slice(0,8),
      changes,media,...authored,...meta(title)});
  }
  return entries;
}
export function createReleaseHistory(buildSha:string,version:string,readGit:(args:string[])=>string,
  now=()=>new Date().toISOString()):ReleaseHistory {
  let entries:ReleaseNote[]=[],historyComplete=false;
  const valid=SHA.test(buildSha);
  if(valid){
    try {
      entries=parseReleaseLog(readGit(['log',buildSha,'--first-parent','--no-show-signature',
        '--pretty=format:%H%x1f%cI%x1f%s%x1f%b%x1e']));
      historyComplete=readGit(['rev-parse','--is-shallow-repository']).trim()==='false'
        && entries.length>0 && entries[0].sha===buildSha.toLowerCase();
    }catch{/* Git-less archives still identify the current build. */}
  }
  if(!entries.length||entries[0]?.sha!==buildSha.toLowerCase()){
    entries=[{sha:valid?buildSha.toLowerCase():'UNKNOWN',title:'Current application build',
      summary:'Detailed commit history was not available when this artifact was built.',
      date:'',branch:'main',pr:null,issues:[],area:'Infrastructure',category:'Maintenance',
      changes:['The application build identity is shown above.'],media:[]}];
    historyComplete=false;
  }
  return {schema:1,buildSha:valid?buildSha.toLowerCase():'UNKNOWN',
    version,builtAt:now(),branch:'main',historyComplete,
    historySource:historyComplete?'first-parent-git':entries.length>1?'partial-git':'build-only',entries};
}
