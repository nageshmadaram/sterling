import React, {useEffect,useMemo,useState} from 'react';
import type {ReleaseHistory,ReleaseNote} from '../../../buildChangelog';
import {explainRelease} from '../../../releaseExplanation';
import type {ReleaseExplanation} from '../../../releaseExplanation';
import './ChangelogPane.css';
import {ReleaseControlPanel} from './ReleaseControlPanel';
import {hasStartupCompleted,useStartupPending} from '../StartupCurtain';

const BUILT_SHA=String(import.meta.env.VITE_BUILD_SHA||'UNKNOWN').toLowerCase();
const commitUrl=(sha:string)=>`https://github.com/nageshmadaram/sterling/commit/${sha}`;
const prUrl=(pr:number)=>`https://github.com/nageshmadaram/sterling/pull/${pr}`;
const PAGE=30;

const validHistory=(value:unknown):value is ReleaseHistory=>{
  if(!value||typeof value!=='object')return false;
  const data=value as Partial<ReleaseHistory>;
  // Never present cached history from another build as the installed version.
  return data.schema===1&&data.buildSha?.toLowerCase()===BUILT_SHA&&
    Array.isArray(data.entries)&&data.entries.length>0&&data.entries[0]?.sha===BUILT_SHA;
};
const KINDS:{value:ReleaseNote['category']|'all';label:string}[]=[
  {value:'all',label:'All'},{value:'Feature',label:'New'},{value:'Fix',label:'Fixes'},
  {value:'Improvement',label:'Improvements'},{value:'Maintenance',label:'Maintenance'},
];
const chipLabel=(category:ReleaseNote['category'])=>
  category==='Feature'?'New':category==='Fix'?'Fix':category==='Improvement'?'Improved':'Maintenance';
const areaLabel=(area:string)=>area==='Infrastructure'?'Updates & reliability':
  area==='Workspace'?'App experience':area==='General'?'Other':area;

const validDate=(value:string)=>{const date=new Date(value);return value&&!Number.isNaN(date.valueOf())?date:null;};
const dayKey=(value:string)=>validDate(value)?.toDateString()??'';
function dayHeading(value:string){
  const date=validDate(value);
  if(!date)return 'Date not recorded';
  const yesterday=new Date();yesterday.setDate(yesterday.getDate()-1);
  if(date.toDateString()===new Date().toDateString())return 'Today';
  if(date.toDateString()===yesterday.toDateString())return 'Yesterday';
  return date.toLocaleDateString(undefined,{day:'numeric',month:'long',year:'numeric'});
}
const timeLabel=(value:string)=>validDate(value)?.toLocaleTimeString(undefined,{hour:'2-digit',minute:'2-digit'})??'';

function Entry({note,explanation,installed}:{note:ReleaseNote;explanation:ReleaseExplanation;installed:boolean}){
  const hasDetail=explanation.points.length>0||!!explanation.significance;
  return <article className="rn-entry" aria-label={explanation.title}>
    <div className="rn-entry__meta">
      <span className={`rn-chip rn-chip--${note.category.toLowerCase()}`}>{chipLabel(note.category)}</span>
      <span>{areaLabel(note.area)}</span>
      {installed&&<span className="rn-installed">Installed</span>}
      <time dateTime={note.date||undefined}>{timeLabel(note.date)}</time>
    </div>
    <h4>{explanation.title}</h4>
    {/* Short historical records have no real summary; say nothing rather than filler. */}
    {explanation.provenance!=='limited'&&<p className="rn-entry__summary">{explanation.summary}</p>}
    <details className="rn-entry__more" open={installed&&hasDetail}>
      <summary>{hasDetail?'Details':'Source'}</summary>
      {explanation.points.length>0&&<ul>{explanation.points.map((point,index)=><li key={index}>{point}</li>)}</ul>}
      {explanation.significance&&<p>{explanation.significance}</p>}
      <p className="rn-entry__links">
        {note.pr&&<a href={prUrl(note.pr)} target="_blank" rel="noopener noreferrer">Pull request #{note.pr}</a>}
        <a href={commitUrl(note.sha)} target="_blank" rel="noopener noreferrer">Commit <code>{note.sha.slice(0,7)}</code></a>
      </p>
    </details>
  </article>;
}

export function ChangelogPane(){
  const [history,setHistory]=useState<ReleaseHistory|null>(null);
  const [error,setError]=useState('');
  const [loading,setLoading]=useState(true);
  // First load: the boot curtain covers this fetch instead of a second loader.
  useStartupPending(loading,true);
  const [query,setQuery]=useState('');
  const [area,setArea]=useState('all');
  const [kind,setKind]=useState<ReleaseNote['category']|'all'>('all');
  const [shown,setShown]=useState(PAGE);
  useEffect(()=>{
    const controller=new AbortController();
    fetch('/sterling-changelog.json',{cache:'no-store',signal:controller.signal})
      .then(async response=>{if(!response.ok)throw Error('Release notes are unavailable.');
        return response.json() as Promise<unknown>;})
      .then(data=>{
        if(!validHistory(data))throw Error('These release notes belong to a different version. Reload to get the current ones.');
        if(!controller.signal.aborted){setHistory(data);setError('');setLoading(false);}
      })
      .catch(reason=>{
        if(!controller.signal.aborted){
          setError(reason instanceof Error?reason.message:'Release notes are unavailable.');
          setLoading(false);
        }
      });
    return ()=>controller.abort();
  },[]);
  const indexed=useMemo(()=>(history?.entries||[]).map(note=>({note,explanation:explainRelease(note)})),[history]);
  const areas=useMemo(()=>[...new Set(indexed.map(({note})=>note.area))],[indexed]);
  const visible=useMemo(()=>{
    const words=query.toLocaleLowerCase().trim();
    return indexed.filter(({note,explanation})=>
      (area==='all'||note.area===area)&&(kind==='all'||note.category===kind)&&
      (!words||[explanation.title,explanation.summary,...explanation.points,note.title,
        note.pr?`#${note.pr}`:'',note.sha].join(' ').toLocaleLowerCase().includes(words)));
  },[indexed,area,kind,query]);
  const groups=useMemo(()=>{
    const out:{key:string;heading:string;items:typeof visible}[]=[];
    for(const item of visible.slice(0,shown)){
      const key=dayKey(item.note.date);
      const last=out[out.length-1];
      if(last&&last.key===key)last.items.push(item);
      else out.push({key,heading:dayHeading(item.note.date),items:[item]});
    }
    return out;
  },[visible,shown]);
  const filtered=!!query||area!=='all'||kind!=='all';
  const clear=()=>{setQuery('');setArea('all');setKind('all');setShown(PAGE);};
  const built=history?validDate(history.builtAt):null;
  return <section className="rn-page" aria-label="Release notes">
    <header className="rn-head">
      <h2>Release notes</h2>
      <p aria-label="Installed application build">
        {history?`Version ${history.version}`:'Sterling'} · build <code>{BUILT_SHA==='UNKNOWN'?'unknown':BUILT_SHA.slice(0,12)}</code>
        {built&&<> · installed {built.toLocaleDateString(undefined,{day:'numeric',month:'short'})}</>}
      </p>
    </header>

    <ReleaseControlPanel />
    {loading&&hasStartupCompleted()&&<p className="rn-state" role="status">Loading release notes…</p>}
    {error&&<div className="rn-state" role="alert">
      <p>{error}</p>
      <button type="button" className="sdl-btn sdl-btn--secondary sdl-btn--regular" onClick={()=>window.location.reload()}>Reload</button>
    </div>}

    {history&&<>
      <div className="rn-filters" role="search">
        <input type="search" aria-label="Search release notes" placeholder="Search" value={query}
          onChange={e=>{setQuery(e.target.value);setShown(PAGE);}}/>
        <div className="rn-kinds" role="group" aria-label="Type of change">
          {KINDS.map(option=><button key={option.value} type="button" aria-pressed={kind===option.value}
            onClick={()=>{setKind(option.value);setShown(PAGE);}}>{option.label}</button>)}
        </div>
        <select aria-label="Area" value={area} onChange={e=>{setArea(e.target.value);setShown(PAGE);}}>
          <option value="all">All areas</option>
          {areas.map(value=><option key={value} value={value}>{areaLabel(value)}</option>)}
        </select>
      </div>
      {!history.historyComplete&&<p className="rn-note" role="status">Older releases are not included in this version's history.</p>}
      {groups.map(group=><section key={group.key||group.heading} className="rn-day" aria-label={group.heading}>
        <h3>{group.heading}</h3>
        {group.items.map(({note,explanation})=>
          <Entry key={note.sha} note={note} explanation={explanation} installed={note.sha===BUILT_SHA}/>)}
      </section>)}
      {!visible.length&&<div className="rn-state" role="status">
        <p>No release notes match.</p>
        <button type="button" className="sdl-btn sdl-btn--secondary sdl-btn--regular" onClick={clear}>Show all</button>
      </div>}
      {visible.length>shown&&<button type="button" className="rn-more sdl-btn sdl-btn--secondary sdl-btn--regular"
        onClick={()=>setShown(n=>n+PAGE)}>Show older releases</button>}
      {filtered&&visible.length>0&&<p className="rn-note">{visible.length.toLocaleString()} matching · <button type="button" className="rn-link" onClick={clear}>Clear filters</button></p>}
    </>}
  </section>;
}
