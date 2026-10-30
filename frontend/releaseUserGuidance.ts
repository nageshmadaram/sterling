/** User-facing summaries based on recorded Git metadata, never guessed from a SHA. */
import type {ReleaseNote} from './buildChangelog';

export type UserReleaseGuide={
  sections:string[];
  device:string;
  headline:string;
  whatChanged:string;
  before:string;
  after:string;
  verify:string;
  documented:boolean;
};

const SECTION_RULES:[string,RegExp][]=[
  ['UI & Navigation',/\b(?:ui|ux|theme|colour|color|contrast|layout|navigation|navbar|sidebar|header|footer|modal|dialog|window|overlay|drawer|popover|search|styling|responsive|button|tooltip|menu|panel|appearance|changelog)\b/i],
  ['TV & Radio',/\b(?:tv|radio|media|iptv|epg|player|channel|station|stream|audio|video|queue|pip|miniplayer|playback)\b/i],
  ['Trading & Signals',/\b(?:kite|trading|order|signal|snapback|supertrend|gamma|ema|strategy|portfolio|backtest|broker|market|risk)\w*/i],
  ['Accounts & Access',/\b(?:auth|account|login|profile|permission|access|security|mfa|session|password)\w*/i],
  ['Performance & Reliability',/\b(?:performance|latency|slow|speed|cache|timeout|crash|freeze|recovery|reliability|loader|loading|startup)\w*/i],
  ['Deployment & Updates',/\b(?:deploy|publish|release|host|build|cloudflare|tunnel|pipeline|version|changelog|manifest|github)\w*/i],
  ['Maintenance & Docs',/\b(?:docs|readme|test|ci|chore|lint|refactor|dependency|dependencies|migration|cleanup)\w*/i],
];
const AREA_SECTION:Record<string,string>={
  'TV & Radio':'TV & Radio',Trading:'Trading & Signals',Workspace:'UI & Navigation',
  Accounts:'Accounts & Access',Infrastructure:'Deployment & Updates',General:'Other changes',
};
const sentence=(value:string)=>{
  const trimmed=value.replace(/\s+/g,' ').trim().replace(/[.;:]+$/,'');
  return trimmed ? trimmed.charAt(0).toUpperCase()+trimmed.slice(1)+'.':'Change details not recorded.';
};
const plainSubject=(title:string)=>title
  .replace(/^(?:feat|fix|perf|refactor|docs|test|build|ci|chore|style)(?:\([^)]*\))?:\s*/i,'')
  .replace(/\s*\(#\d+\)\s*$/,'')
  .replace(/[_]+/g,' ').trim();
const deviceFromRecord=(text:string)=>{
  if(/\b(?:mobile[- ]only|phone[- ]only|only (?:on|for) (?:mobile|phones?))\b/i.test(text))return 'Mobile only';
  if(/\b(?:desktop[- ]only|only (?:on|for) desktop)\b/i.test(text))return 'Desktop only';
  const mobile=/\b(?:mobile|phones?|android|ios|iphone)\b/i.test(text);
  const desktop=/\b(?:desktop|laptop|computer)\b/i.test(text);
  if(mobile&&desktop)return 'Mobile + desktop mentioned';
  if(mobile)return 'Mobile mentioned';
  if(desktop)return 'Desktop mentioned';
  return 'Device not specified';
};
const SECTION_HINT:Record<string,string>={
  'UI & Navigation':'Open the relevant screen and inspect the named control or layout.',
  'TV & Radio':'Open TV or Radio and inspect the named player feature.',
  'Trading & Signals':'Open KITE and inspect the named feature, if visible in the app.',
  'Accounts & Access':'Check the relevant account or access screen, if applicable.',
  'Performance & Reliability':'Repeat the action named in the release and observe its behavior.',
  'Deployment & Updates':'This change may not produce a visible UI difference.',
  'Maintenance & Docs':'This change may not produce a visible UI difference.',
  'Other changes':'This record does not identify an exact screen to check.',
};
type Detail={before:string;after:string;verify:string;whatChanged:string};
const RECORDED_GUIDES:{match:RegExp;detail:Detail}[]=[
  {match:/(?:light.theme|light.mode).*search.*(?:tv|radio|media)|(?:tv|radio|media).*search.*(?:light.theme|light.mode)|tv\/?radio search fields/i,
   detail:{
     whatChanged:'TV and Radio search now follows the Light theme, including suggestions and the phone search screen.',
     before:'Search fields and suggestions could remain dark while Sterling was in Light mode.',
     after:'Search fields, suggestions and the mobile search overlay use the Light theme colors.',
     verify:'Select Light mode, open TV or Radio, and use Search. On a phone, open the expanded search screen and inspect its colors.'}},
  {match:/\bchangelog\b.*\b(?:timestamp|seconds|hours|minutes|time zone|timezone)\b/i,
   detail:{
     whatChanged:'The Changelog now shows full local dates and times, including seconds and timezone.',
     before:'Release dates and build dates displayed only the calendar date.',
     after:'The build date and past commit dates include hours, minutes, seconds and timezone.',
     verify:'Open KITE → Changelog. Compare the Built timestamp with the Release date on current and older entries.'}},
  {match:/\bchangelog\b.*\b(?:user.facing|plain.english|before.after|user perspective|device)\b/i,
   detail:{
     whatChanged:'The Changelog explains updates in everyday language and groups them by affected section and device.',
     before:'Release entries mainly showed technical commit descriptions and GitHub references.',
     after:'Each release has a section, device evidence, a before/after explanation and verification guidance where recorded.',
     verify:'Open KITE → Changelog; expand this release and an older release, then try the Section and Device filters.'}},
  {match:/\b(?:release to refresh|double loaders?)\b/i,
   detail:{
     whatChanged:'The release records a change to the TV refresh indicator.',
     before:'The TV refresh screen showed extra loading or refresh text, according to the release description.',
     after:'The refresh indicator was updated as described by this commit.',
     verify:'On a phone, open TV and pull down to refresh. Compare the indicator with the behavior described in the commit.'}},
  {match:/\b(?:back.*radio.*tv|radio.*tv.*back|tv.*radio.*back)\b/i,
   detail:{
     whatChanged:'The release records a change to Back navigation between TV and Radio.',
     before:'The Back action could return to the wrong media screen, according to the release description.',
     after:'Back navigation was updated to avoid that transition.',
     verify:'On a phone, switch between TV and Radio and use Back. Check the destination against the release description.'}},
];

export function describeReleaseForUsers(note:ReleaseNote):UserReleaseGuide {
  const text=[note.title,note.summary,...note.changes].join(' ');
  const sections=SECTION_RULES.filter(([,pattern])=>pattern.test(text)).map(([label])=>label);
  if(!sections.length)sections.push(AREA_SECTION[note.area]||'Other changes');
  const device=/light.theme tv\/radio search fields|changelog.*(?:full.*timestamp|user.facing|plain.english|before.after)/i.test(note.title)
    ? 'Mobile + desktop' : deviceFromRecord(text);
  const subject=plainSubject(note.title)||'Update details not recorded';
  const prefix=/^fix\b/i.test(note.title)?'Fixed':
    /^feat\b/i.test(note.title)?'Added':
    /^perf\b/i.test(note.title)?'Performance update':
    /^docs\b/i.test(note.title)?'Documentation update':
    /^(?:chore|ci|test|build)\b/i.test(note.title)?'Maintenance update':'Updated';
  const headline=`${prefix}: ${subject}`;
  // Only curated, unambiguous records receive specific past behavior claims.
  const recorded=RECORDED_GUIDES.find(rule=>rule.match.test(note.title));
  // Future commit bodies may supply explicit user-level fields. Honor exactly
  // what the author recorded instead of extrapolating from technical titles.
  const labeled=(labels:string[])=>{
    const pattern=new RegExp(`^(?:${labels.join('|')})\\s*:\\s*(.+)/** User-facing summaries based on recorded Git metadata, never guessed from a SHA. */
import type {ReleaseNote} from './buildChangelog';

export type UserReleaseGuide={
  sections:string[];
  device:string;
  headline:string;
  whatChanged:string;
  before:string;
  after:string;
  verify:string;
  documented:boolean;
};

const SECTION_RULES:[string,RegExp][]=[
  ['UI & Navigation',/\b(?:ui|ux|theme|colour|color|contrast|layout|navigation|navbar|sidebar|header|footer|modal|dialog|window|overlay|drawer|popover|search|styling|responsive|button|tooltip|menu|panel|appearance|changelog)\b/i],
  ['TV & Radio',/\b(?:tv|radio|media|iptv|epg|player|channel|station|stream|audio|video|queue|pip|miniplayer|playback)\b/i],
  ['Trading & Signals',/\b(?:kite|trading|order|signal|snapback|supertrend|gamma|ema|strategy|portfolio|backtest|broker|market|risk)\w*/i],
  ['Accounts & Access',/\b(?:auth|account|login|profile|permission|access|security|mfa|session|password)\w*/i],
  ['Performance & Reliability',/\b(?:performance|latency|slow|speed|cache|timeout|crash|freeze|recovery|reliability|loader|loading|startup)\w*/i],
  ['Deployment & Updates',/\b(?:deploy|publish|release|host|build|cloudflare|tunnel|pipeline|version|changelog|manifest|github)\w*/i],
  ['Maintenance & Docs',/\b(?:docs|readme|test|ci|chore|lint|refactor|dependency|dependencies|migration|cleanup)\w*/i],
];
const AREA_SECTION:Record<string,string>={
  'TV & Radio':'TV & Radio',Trading:'Trading & Signals',Workspace:'UI & Navigation',
  Accounts:'Accounts & Access',Infrastructure:'Deployment & Updates',General:'Other changes',
};
const sentence=(value:string)=>{
  const trimmed=value.replace(/\s+/g,' ').trim().replace(/[.;:]+$/,'');
  return trimmed ? trimmed.charAt(0).toUpperCase()+trimmed.slice(1)+'.':'Change details not recorded.';
};
const plainSubject=(title:string)=>title
  .replace(/^(?:feat|fix|perf|refactor|docs|test|build|ci|chore|style)(?:\([^)]*\))?:\s*/i,'')
  .replace(/\s*\(#\d+\)\s*$/,'')
  .replace(/[_]+/g,' ').trim();
const deviceFromRecord=(text:string)=>{
  if(/\b(?:mobile[- ]only|phone[- ]only|only (?:on|for) (?:mobile|phones?))\b/i.test(text))return 'Mobile only';
  if(/\b(?:desktop[- ]only|only (?:on|for) desktop)\b/i.test(text))return 'Desktop only';
  const mobile=/\b(?:mobile|phones?|android|ios|iphone)\b/i.test(text);
  const desktop=/\b(?:desktop|laptop|computer)\b/i.test(text);
  if(mobile&&desktop)return 'Mobile + desktop mentioned';
  if(mobile)return 'Mobile mentioned';
  if(desktop)return 'Desktop mentioned';
  return 'Device not specified';
};
const SECTION_HINT:Record<string,string>={
  'UI & Navigation':'Open the relevant screen and inspect the named control or layout.',
  'TV & Radio':'Open TV or Radio and inspect the named player feature.',
  'Trading & Signals':'Open KITE and inspect the named feature, if visible in the app.',
  'Accounts & Access':'Check the relevant account or access screen, if applicable.',
  'Performance & Reliability':'Repeat the action named in the release and observe its behavior.',
  'Deployment & Updates':'This change may not produce a visible UI difference.',
  'Maintenance & Docs':'This change may not produce a visible UI difference.',
  'Other changes':'This record does not identify an exact screen to check.',
};
type Detail={before:string;after:string;verify:string;whatChanged:string};
const RECORDED_GUIDES:{match:RegExp;detail:Detail}[]=[
  {match:/(?:light.theme|light.mode).*search.*(?:tv|radio|media)|(?:tv|radio|media).*search.*(?:light.theme|light.mode)|tv\/?radio search fields/i,
   detail:{
     whatChanged:'TV and Radio search now follows the Light theme, including suggestions and the phone search screen.',
     before:'Search fields and suggestions could remain dark while Sterling was in Light mode.',
     after:'Search fields, suggestions and the mobile search overlay use the Light theme colors.',
     verify:'Select Light mode, open TV or Radio, and use Search. On a phone, open the expanded search screen and inspect its colors.'}},
  {match:/\bchangelog\b.*\b(?:timestamp|seconds|hours|minutes|time zone|timezone)\b/i,
   detail:{
     whatChanged:'The Changelog now shows full local dates and times, including seconds and timezone.',
     before:'Release dates and build dates displayed only the calendar date.',
     after:'The build date and past commit dates include hours, minutes, seconds and timezone.',
     verify:'Open KITE → Changelog. Compare the Built timestamp with the Release date on current and older entries.'}},
  {match:/\bchangelog\b.*\b(?:user.facing|plain.english|before.after|user perspective|device)\b/i,
   detail:{
     whatChanged:'The Changelog explains updates in everyday language and groups them by affected section and device.',
     before:'Release entries mainly showed technical commit descriptions and GitHub references.',
     after:'Each release has a section, device evidence, a before/after explanation and verification guidance where recorded.',
     verify:'Open KITE → Changelog; expand this release and an older release, then try the Section and Device filters.'}},
  {match:/\b(?:release to refresh|double loaders?)\b/i,
   detail:{
     whatChanged:'The release records a change to the TV refresh indicator.',
     before:'The TV refresh screen showed extra loading or refresh text, according to the release description.',
     after:'The refresh indicator was updated as described by this commit.',
     verify:'On a phone, open TV and pull down to refresh. Compare the indicator with the behavior described in the commit.'}},
  {match:/\b(?:back.*radio.*tv|radio.*tv.*back|tv.*radio.*back)\b/i,
   detail:{
     whatChanged:'The release records a change to Back navigation between TV and Radio.',
     before:'The Back action could return to the wrong media screen, according to the release description.',
     after:'Back navigation was updated to avoid that transition.',
     verify:'On a phone, switch between TV and Radio and use Back. Check the destination against the release description.'}},
];

export function describeReleaseForUsers(note:ReleaseNote):UserReleaseGuide {
  const text=[note.title,note.summary,...note.changes].join(' ');
  const sections=SECTION_RULES.filter(([,pattern])=>pattern.test(text)).map(([label])=>label);
  if(!sections.length)sections.push(AREA_SECTION[note.area]||'Other changes');
  const device=/light.theme tv\/radio search fields|changelog.*(?:full.*timestamp|user.facing|plain.english|before.after)/i.test(note.title)
    ? 'Mobile + desktop' : deviceFromRecord(text);
  const subject=plainSubject(note.title)||'Update details not recorded';
  const prefix=/^fix\b/i.test(note.title)?'Fixed':
    /^feat\b/i.test(note.title)?'Added':
    /^perf\b/i.test(note.title)?'Performance update':
    /^docs\b/i.test(note.title)?'Documentation update':
    /^(?:chore|ci|test|build)\b/i.test(note.title)?'Maintenance update':'Updated';
  const headline=`${prefix}: ${subject}`;
  // Only curated, unambiguous records receive specific past behavior claims.
,'i');
    for(const line of note.changes){
      const match=pattern.exec(line.trim());
      if(match?.[1])return sentence(match[1]);
    }
    return '';
  };
  const explicitBefore=labeled(['before','earlier','previously']);
  const explicitAfter=labeled(['after','now','updated behavior']);
  const explicitVerify=labeled(['verify','how to verify','how to check','where to check']);
  const explicitWhat=labeled(['what changed','user impact','user change']);
  const hint=SECTION_HINT[sections[0]]||SECTION_HINT['Other changes'];
  const firstChange=note.changes.find(change=>
    change.trim()&&change.trim()!==note.summary.trim()&&change.trim()!==subject&&
    !/^(?:before|earlier|previously|after|now|updated behavior|verify|how to verify|how to check|where to check|what changed|user impact|user change)\\s*:/i.test(change));
  return {
    sections,device,headline,
    whatChanged:explicitWhat||recorded?.detail.whatChanged||sentence(firstChange||subject),
    before:explicitBefore||recorded?.detail.before||'Not described in the available commit history.',
    after:explicitAfter||recorded?.detail.after||`This commit records: ${sentence(subject)}`,
    verify:explicitVerify||recorded?.detail.verify||`${hint} Exact UI verification steps were not recorded for this commit.`,
    documented:!!recorded||!!(explicitBefore&&explicitAfter&&explicitVerify),
  };
}
