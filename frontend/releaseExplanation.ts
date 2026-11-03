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
};

const stripPrefix=(value:string)=>value
  .replace(/^(?:feat|fix|perf|refactor|docs|test|build|ci|chore|style)(?:\([^)]*\))?!?:\s*/i,'')
  .replace(/\s*\(#\d+\)\s*$/,'')
  .replace(/[_]+/g,' ')
  .replace(/\s+/g,' ')
  .trim();

const terminal=(value:string)=>/[.!?]$/.test(value)?value:`${value}.`;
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
  const kind=/^fix\b/i.test(note.title)?'Fix':/^feat\b/i.test(note.title)?'New':null;
  const headline=kind===null?title:kind==='New'?title:`Fixed: ${title}`;
  return {title:headline,summary,points,
    ...(note.userImpact?{significance:terminal(note.userImpact)}:{}),
    provenance:note.userSummary||note.userDetails?.length||note.userImpact||details.length?'commit':'limited'};
}
