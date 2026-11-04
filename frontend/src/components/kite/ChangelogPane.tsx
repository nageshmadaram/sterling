import React, {useEffect,useMemo,useState} from 'react';
import type {ReleaseHistory,ReleaseNote} from '../../../buildChangelog';
import {explainRelease} from '../../../releaseExplanation';
import type {ReleaseExplanation} from '../../../releaseExplanation';
import './ChangelogPane.css';
import {hasStartupCompleted,useStartupPending} from '../StartupCurtain';

const BUILT_SHA=String(import.meta.env.VITE_BUILD_SHA||'UNKNOWN').toLowerCase();
const commitUrl=(sha:string)=>`https://github.com/nageshmadaram/sterling/commit/${sha}`;
const prUrl=(pr:number)=>`https://github.com/nageshmadaram/sterling/pull/${pr}`;
const dateLabel=(value:string)=>{
  const date=new Date(value);
  return !value||Number.isNaN(date.valueOf())?'Date not recorded':
    date.toLocaleString(undefined,{day:'numeric',month:'short',year:'numeric',
      hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23',timeZoneName:'short'});
};
const validHistory=(value:unknown):value is ReleaseHistory=>{
  if(!value||typeof value!=='object')return false;
  const data=value as Partial<ReleaseHistory>;
  // Never present cached history from another build as the installed version.
  return data.schema===1&&data.buildSha?.toLowerCase()===BUILT_SHA&&
    Array.isArray(data.entries)&&data.entries.length>0&&data.entries[0]?.sha===BUILT_SHA;
};
const categoryLabel=(category:ReleaseNote['category'])=>
  category==='Feature'?'New feature':category==='Fix'?'Fix':
  category==='Improvement'?'Improvement':'Maintenance';
const areaLabel=(area:string)=>area==='Infrastructure'?'Updates & reliability':
  area==='Workspace'?'App experience':area==='General'?'Other updates':area;

function ReleaseCard({note,explanation,current}:{note:ReleaseNote;explanation:ReleaseExplanation;current:boolean}){
  const [expanded,setExpanded]=useState(current);
  const detailsId=`release-details-${note.sha}`;
  const rawChanges=note.changes.filter(change=>
    change.trim()&&change.trim()!==note.summary.trim()&&change.trim()!==note.title.trim());
  return <article className={`release-card${current?' release-card-current':''}`}
    aria-label={`${current?'Latest change: ':''}${explanation.title}`}>
    <div className="release-card-top">
      <span className="release-card-context">
        {areaLabel(note.area)} <span aria-hidden="true">·</span> {categoryLabel(note.category)}
      </span>
      <time className="release-card-date" dateTime={note.date||undefined}>{dateLabel(note.date)}</time>
    </div>
    <h3>{explanation.title}</h3>
    <p className="release-summary">{explanation.summary}</p>
    {current&&<p className="release-current-label">Latest entry in this build</p>}
    <div className="release-card-actions">
      <button type="button" aria-expanded={expanded} aria-controls={detailsId}
        onClick={()=>setExpanded(value=>!value)}>
        {expanded?'Less information':'Read full explanation'}
        <span aria-hidden="true">{expanded?'−':'+'}</span>
      </button>
      {note.pr&&<a href={prUrl(note.pr)} target="_blank" rel="noopener noreferrer">
        PR #{note.pr} <span aria-hidden="true">↗</span></a>}
      <a href={commitUrl(note.sha)} target="_blank" rel="noopener noreferrer">
        Source <span aria-hidden="true">↗</span></a>
    </div>
    <div className="release-detail" id={detailsId} hidden={!expanded}>
      {explanation.points.length>0&&<>
        <h4>What was updated</h4>
        <ul className="release-explanation-list">
          {explanation.points.map((point,index)=><li key={index}>{point}</li>)}
        </ul>
      </>}
      {explanation.significance&&<div className="release-significance">
        <h4>Why it matters</h4><p>{explanation.significance}</p>
      </div>}
      {explanation.provenance==='limited'&&
        <p className="release-limited-note">
          This older record does not include enough detail for a fuller explanation.
          The original {note.pr?'pull request':'commit'} may contain more information.
        </p>}
      <details className="release-technical">
        <summary>Original release information</summary>
        <dl>
          <div><dt>Commit</dt><dd><code>{note.sha}</code></dd></div>
          {note.sourceBranch&&<div><dt>Source branch</dt><dd><code>{note.sourceBranch}</code></dd></div>}
          <div><dt>Original title</dt><dd>{note.title}</dd></div>
        </dl>
        {rawChanges.length>0&&<>
          <h5>Recorded change notes</h5>
          <ul>{rawChanges.map((change,index)=><li key={index}>{change}</li>)}</ul>
        </>}
        {(note.issues?.length??0)>0&&<div className="release-issue-links">
          {(note.issues??[]).map(issue=><a key={issue}
            href={`https://github.com/nageshmadaram/sterling/issues/${issue}`}
            target="_blank" rel="noopener noreferrer">Issue #{issue} ↗</a>)}
        </div>}
      </details>
      {note.media.length>0&&<div className="release-media" aria-label="Release images">
        {note.media.map((asset,index)=><a key={index} href={asset.url} target="_blank" rel="noopener noreferrer">
          <img src={asset.url} alt={asset.alt} loading="lazy"/><small>{asset.alt} ↗</small>
        </a>)}
      </div>}
    </div>
  </article>;
}

export function ChangelogPane(){
  const [history,setHistory]=useState<ReleaseHistory|null>(null);
  const [error,setError]=useState('');
  const [loading,setLoading]=useState(true);
  // First load: the boot curtain covers this fetch instead of a second loader.
  useStartupPending(loading,true);
  const [query,setQuery]=useState('');
  const [area,setArea]=useState('All areas');
  const [category,setCategory]=useState('All changes');
  const [year,setYear]=useState('All years');
  const [pageSize,setPageSize]=useState(12);
  useEffect(()=>{
    const controller=new AbortController();
    fetch('/sterling-changelog.json',{cache:'no-store',signal:controller.signal})
      .then(async response=>{if(!response.ok)throw Error('Release history unavailable');
        return response.json() as Promise<unknown>;})
      .then(data=>{
        if(!validHistory(data))throw Error('Release history does not match this build. Reload to try again.');
        if(!controller.signal.aborted){setHistory(data);setError('');setLoading(false);}
      })
      .catch(reason=>{
        if(!controller.signal.aborted){
          setError(reason instanceof Error?reason.message:'Release history unavailable');
          setLoading(false);
        }
      });
    return ()=>controller.abort();
  },[]);
  const notes=useMemo(()=>history?.entries||[],[history]);
  const indexed=useMemo(()=>notes.map(note=>({note,explanation:explainRelease(note)})),[notes]);
  const areas=useMemo(()=>['All areas',...new Set(notes.map(note=>note.area))],[notes]);
  const categories=useMemo(()=>['All changes',...new Set(notes.map(note=>note.category))],[notes]);
  const years=useMemo(()=>['All years',...new Set(notes.map(note=>note.date.slice(0,4)).filter(Boolean))],[notes]);
  const latest=indexed[0];
  const visible=useMemo(()=>{
    const words=query.toLocaleLowerCase().trim();
    return indexed.slice(1).filter(({note,explanation})=>
      (area==='All areas'||note.area===area)&&
      (category==='All changes'||note.category===category)&&
      (year==='All years'||note.date.startsWith(year))&&
      (!words||[note.title,note.summary,note.area,note.category,note.sha,note.date,
        explanation.title,explanation.summary,...explanation.points,
        note.pr?`#${note.pr}`:'',...(note.issues||[]).map(issue=>`#${issue}`),
        ...note.changes].join(' ').toLocaleLowerCase().includes(words)));
  },[indexed,area,category,year,query]);
  const resetPage=()=>setPageSize(12);
  const clearFilters=()=>{setQuery('');setArea('All areas');setCategory('All changes');setYear('All years');resetPage();};
  return <section className="sterling-release-center kite-settings-hub" aria-label="Sterling release history">
    <div className="release-container">
      <header className="release-hero">
        <div className="release-eyebrow">STERLING <span aria-hidden="true">/</span> UPDATES</div>
        <h2>What's new in Sterling</h2>
        <p className="release-intro">Discover what's improved, what's been fixed, and why each update matters.
          Written to be useful without requiring technical knowledge.</p>
        <div className="release-build-bar">
          <div><span className="release-build-kicker">Installed version</span>
            <strong>{history?`v${history.version}`:'Sterling'} <code>{BUILT_SHA==='UNKNOWN'?'Unknown':BUILT_SHA.slice(0,12)}</code></strong>
          </div>
          <details className="release-build-details">
            <summary>Build information</summary>
            <dl>
              <div><dt>Full version ID</dt><dd><code>{BUILT_SHA}</code></dd></div>
              {history&&<div><dt>Built</dt><dd>{dateLabel(history.builtAt)}</dd></div>}
              {history&&<div><dt>History available</dt><dd>{history.entries.length.toLocaleString()} commits</dd></div>}
            </dl>
          </details>
        </div>
      </header>

      {loading&&hasStartupCompleted()&&<div className="release-message" role="status">Loading updates…</div>}
      {error&&<div className="release-message" role="alert">
        <strong>Unable to load updates</strong><p>{error}</p>
        <button type="button" onClick={()=>window.location.reload()}>Reload app</button>
      </div>}

      {history&&<>
        {!history.historyComplete&&<p className="release-history-notice" role="status">
          Some older updates are not included in this build's history.
        </p>}
        <div className="release-section-title"><div><p className="release-section-kicker">LATEST</p>
          <h3>Most recent change</h3></div></div>
        {latest&&<ReleaseCard key={latest.note.sha} note={latest.note} explanation={latest.explanation} current/>}
        <div className="release-history-heading"><div>
          <p className="release-section-kicker">EXPLORE</p>
          <h3>Earlier updates</h3>
          <p>Browse Sterling's recorded changes, most recent first.</p>
        </div><span>{visible.length.toLocaleString()} entries</span></div>
        <div className="release-filters" role="search" aria-label="Find updates">
          <label className="release-search"><span>Search</span>
            <input type="search" value={query} onChange={e=>{setQuery(e.target.value);resetPage();}}
              placeholder="Search a feature, PR number, or change…"/></label>
          <label><span>Area</span><select value={area} onChange={e=>{setArea(e.target.value);resetPage();}}>
            {areas.map(value=><option key={value} value={value}>{value==='All areas'?value:areaLabel(value)}</option>)}</select></label>
          <label><span>Type</span><select value={category} onChange={e=>{setCategory(e.target.value);resetPage();}}>
            {categories.map(value=><option key={value} value={value}>{value==='All changes'?value:categoryLabel(value as ReleaseNote['category'])}</option>)}</select></label>
          <label><span>Year</span><select value={year} onChange={e=>{setYear(e.target.value);resetPage();}}>
            {years.map(value=><option key={value}>{value}</option>)}</select></label>
          {(query||area!=='All areas'||category!=='All changes'||year!=='All years')&&
            <button className="release-clear" type="button" onClick={clearFilters}>Clear filters</button>}
        </div>
        <div className="release-list">
          {visible.slice(0,pageSize).map(({note,explanation})=>
            <ReleaseCard key={note.sha} note={note} explanation={explanation} current={false}/>)}
          {!visible.length&&<div className="release-message">No updates match your search.
            <button type="button" onClick={clearFilters}>Show all updates</button></div>}
        </div>
        {visible.length>pageSize&&<button className="release-show-more" type="button" onClick={()=>setPageSize(n=>n+20)}>
          Show more updates <span aria-hidden="true">↓</span>
        </button>}
        <p className="release-disclaimer">These entries come from the version of Sterling you are using.
          Dates describe saved code changes, not confirmed publication times.
          Older entries may have less detail because their original records were brief.
          Links open the original GitHub record.</p>
      </>}
    </div>
  </section>;
}
