/** Evidence-bounded, plain-language explanations for Release Center entries.
 *
 * Historical commits do not necessarily contain their PR descriptions. Never
 * invent verification results, affected devices, or claimed user benefits.
 * Editorial entries are reviewed against the linked PR before publication.
 */
import type {ReleaseNote} from './buildChangelog';

export type ReleaseExplanation={
  title:string;
  summary:string;
  points:string[];
  significance?:string;
  provenance:'reviewed'|'commit'|'limited';
};

const REVIEWED:Record<number,Omit<ReleaseExplanation,'provenance'>>={
  464:{
    title:'Clearer explanations when an update is blocked',
    summary:'Sterling now explains which safety check prevented an interface-only update from being published. Previously, the update process could stop with a general error that did not identify the reason.',
    points:[
      'The update process reports whether the running backend and the proposed interface have been verified as compatible.',
      'It identifies specific problems, such as missing source information, changed backend or interface contracts, or a change that is not permitted for an interface-only update.',
      'The existing safety checks remain in place. This change improves the explanation; it does not bypass a blocked update or restart the trading backend.',
    ],
    significance:'This helps diagnose a blocked release. It is not confirmation that an update was successfully published.',
  },
  495:{
    title:'Removed an unnecessary automated dependency check',
    summary:'Sterling no longer asks its dependency update service to scan the repository root as an npm project. The repository has separate package directories, so the root entry was not appropriate.',
    points:[
      'Removed only the root npm check from the dependency update configuration.',
      'The existing checks for configured package directories remain unchanged.',
    ],
    significance:'This is a maintenance change to automated update checks; it does not alter a feature in the application.',
  },
  504:{
    title:'TV and Radio open faster',
    summary:'The TV and Radio players now load their scripts and styles from the browser cache after the first visit, instead of downloading them again every time.',
    points:[
      'Player files are tied to the installed version, so a new release still loads fresh files.',
    ],
  },
  505:{
    title:'New ways to find stations in TV and Radio',
    summary:'Queues now start with stations related to what you are playing, and new explorers let you browse by country, language and similar stations without filling in search fields.',
    points:[
      'Atlas browses by country, Voices by language and Orbit by stations similar to the current one.',
    ],
  },
  506:{
    title:'Choose your loading animations',
    summary:'Loading screens use animated Icons8 illustrations with short workspace phrases. In Settings you can pick one favourite, shuffle through several, or turn animations off.',
    points:[],
  },
  507:{
    title:'One design system for Sterling',
    summary:'Colours, text sizes, spacing and corner shapes now come from one shared set of design tokens, so screens look consistent with each other.',
    points:['No screen should look different yet; this is the base the following updates build on.'],
  },
  508:{
    title:'Consistent buttons, switches and sheets',
    summary:'Buttons, switches, tabs, lists and pop-up sheets share one look and behave the same way everywhere, including keyboard focus and closing.',
    points:[],
  },
  509:{
    title:'Tidier footer and phone tab bar',
    summary:'The desktop footer and the phone tab bar use the same sizes and icons, with larger tap targets on phones.',
    points:[],
  },
  510:{
    title:'Notifications open as a side panel',
    summary:'Notifications and the footer sheets now open as a panel from the side on desktop and as a sheet from the bottom on phones.',
    points:[],
  },
  511:{
    title:'One loading screen instead of three',
    summary:'Sterling now shows a single animated loading screen while it starts, and it stays until your first data has arrived instead of leaving a blank page.',
    points:[],
  },
  512:{
    title:'Refresh one section without reloading the app',
    summary:'Each section shows how fresh its data is. When data is more than a minute old, a Refresh button appears that updates just that section.',
    points:[
      'Press R to refresh the section you are working in.',
      'On a phone, pull down at the top of a section to refresh it.',
    ],
  },
  513:{
    title:'Redesigned account menu',
    summary:'The menu behind your profile picture is reorganised into Appearance, Workspace and App sections, with proper switches and a separate Sign out.',
    points:['On phones it opens as a sheet from the bottom.'],
  },
  514:{
    title:'Credit for Icons8 artwork',
    summary:'The account menu now credits Icons8 for the icons and illustrations used in Sterling.',
    points:[],
  },
};

const stripPrefix=(value:string)=>value
  .replace(/^(?:feat|fix|perf|refactor|docs|test|build|ci|chore|style)(?:\([^)]*\))?!?:\s*/i,'')
  .replace(/\s*\(#\d+\)\s*$/,'')
  .replace(/[_]+/g,' ')
  .replace(/\s+/g,' ')
  .trim();

// Trim stray separators a cut-off commit line ends with before adding a full stop.
const terminal=(value:string)=>{const clean=value.replace(/[\s,;:(\-–—]+$/,'').replace(/\(([^)]*)$/,'$1');return /[.!?)]$/.test(clean)?clean:`${clean}.`;};
const sentence=(value:string)=>value.charAt(0).toLocaleUpperCase()+value.slice(1);
const tidy=(value:string)=>stripPrefix(value).replace(/^[-*]\s*/, '').trim();
const normalized=(value:string)=>tidy(value).toLocaleLowerCase().replace(/[\s.!?]+$/,'');
const meaningful=(value:string)=>value.length>=12&&!/^(?:co-authored-by|signed-off-by|reviewed-by|fixes? #\d+)/i.test(value);

export function explainRelease(note:ReleaseNote):ReleaseExplanation {
  if(note.pr && REVIEWED[note.pr])return {...REVIEWED[note.pr],provenance:'reviewed'};
  const title=tidy(note.title)||'Release details unavailable';
  const unique=new Set<string>();
  const details=note.changes.map(tidy).filter(value=>{
    const key=normalized(value);
    if(!meaningful(value)||key===normalized(note.title)||key===normalized(note.summary)||unique.has(key))return false;
    unique.add(key);return true;
  }).slice(0,5);
  const labeled=(name:RegExp)=>details.find(value=>name.test(value));
  const description=labeled(/^(?:what changed|user impact|summary)\s*:/i);
  const summary=note.userSummary?terminal(note.userSummary):description
    ?terminal(description.replace(/^(?:what changed|user impact|summary)\s*:\s*/i,''))
    :details.length?terminal(details[0]):'The available release record contains a short change title but no detailed explanation.';
  const points=note.userDetails?.length
    ?note.userDetails.map(terminal)
    :details.filter(value=>value!==description&&
        (description!==undefined||value!==details[0]))
      .filter(value=>!/^(?:before|after|how to check|verify|how to verify)\s*:/i.test(value))
      .slice(0,4).map(terminal);
  // Prefer a visible, descriptive headline over literal commit syntax.
  // Scope labels and platform guesses are deliberately not displayed.
  // The category chip already says Fix / New, so the title is just the change, in sentence case.
  return {title:sentence(title),summary,points,
    ...(note.userImpact?{significance:terminal(note.userImpact)}:{}),
    provenance:note.userSummary||note.userDetails?.length||note.userImpact||details.length?'commit':'limited'};
}
