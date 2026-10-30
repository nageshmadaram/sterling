import React, {useEffect,useMemo,useState} from 'react';
import type {ReleaseHistory,ReleaseNote} from '../../../buildChangelog';
import {describeReleaseForUsers} from '../../../releaseUserGuidance';
import type {UserReleaseGuide} from '../../../releaseUserGuidance';
import './ChangelogPane.css';

const BUILT_SHA=String(import.meta.env.VITE_BUILD_SHA||'UNKNOWN').toLowerCase();
const commitUrl=(sha:string)=>`https://github.com/nageshmadaram/sterling/commit/${sha}`;
const prUrl=(pr:number)=>`https://github.com/nageshmadaram/sterling/pull/${pr}`;
const dateLabel=(value:string)=> {
  const date=new Date(value);
  return Number.isNaN(date.valueOf())?'Date unavailable':
    date.toLocaleString(undefined,{day:'numeric',month:'short',year:'numeric',
      hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23',timeZoneName:'short'});
};
const validHistory=(value:unknown):value is ReleaseHistory=>{
  if(!value||typeof value!=='object')return false;
  const data=value as Partial<ReleaseHistory>;
  // A cached manifest for a different deploy must not be presented as the
  // current build. The exact Vite bundle SHA takes precedence at all times.
  return data.schema===1&&data.buildSha?.toLowerCase()===BUILT_SHA&&
    Array.isArray(data.entries)&&data.entries.length>0&&
    data.entries[0]?.sha===BUILT_SHA;
};
const categoryLabel=(category:string)=>category==='Feature'?'New Features':
  category==='Fix'?'Fixes':category==='Improvement'?'Improvements':'Release Notes';

function ReleaseCard({note,guide,current,version}:{note:ReleaseNote;guide:UserReleaseGuide;current:boolean;version:string}){
  const [expanded,setExpanded]=useState(current);
  return <article className={`release-card${current?' release-card-current':''}`}
    aria-label={`${current?'Current build: ':'Previous release: '}${note.title}`}>
    <div className="release-card-top">
      <div className="release-card-identity">
        <span className="release-area">{guide.sections.join(' · ')}</span>
        <span className="release-card-date">{dateLabel(note.date)}</span>
      </div>
      <div className="release-card-tags">
        {current&&<span className="release-tag release-tag-current">Latest · Current build</span>}
        <span className="release-tag" title="Device labels reflect words recorded in the commit; unmentioned devices are not assumed excluded.">{guide.device}</span>
        <span className="release-tag">{note.category}</span>
      </div>
    </div>
    <h3>{guide.headline}</h3>
    <p className="release-summary">{guide.whatChanged}</p>
    <dl className="release-card-meta">
      <div><dt>Version / build</dt><dd><code>{current?`v${version} · `:''}{note.sha.slice(0,12)}</code></dd></div>
      <div><dt>Release date</dt><dd>{dateLabel(note.date)} {note.date&&<small>(commit)</small>}</dd></div>
      <div><dt>{note.sourceBranch?'Source branch':'Release branch'}</dt>
        <dd><code>{note.sourceBranch||note.branch}</code></dd></div>
      <div><dt>Reference</dt><dd className="release-reference-links">{note.pr?
        <a href={prUrl(note.pr)} target="_blank" rel="noopener noreferrer">PR #{note.pr} ↗</a>:
        <a href={commitUrl(note.sha)} target="_blank" rel="noopener noreferrer">Commit {note.sha.slice(0,7)} ↗</a>}
        {note.issues?.map(issue=><a key={issue} href={`https://github.com/nageshmadaram/sterling/issues/${issue}`} target="_blank" rel="noopener noreferrer">Issue #{issue} ↗</a>)}
        <a href={commitUrl(note.sha)} target="_blank" rel="noopener noreferrer">View source ↗</a>
      </dd></div>
    </dl>
    <div className="release-card-actions">
      <button type="button" aria-expanded={expanded} onClick={()=>setExpanded(v=>!v)}>
        {expanded?'Hide details':'View changes'} <span aria-hidden="true">{expanded?'−':'+'}</span>
      </button>
    </div>
    {expanded&&<div className="release-detail">
      <h4>What changed for users</h4>
      <dl className="release-impact" aria-label="Before and after details">
        <div><dt>Section</dt><dd>{guide.sections.join(' · ')}</dd></div>
        <div><dt>Devices</dt><dd>{guide.device}</dd></div>
        <div><dt>Earlier</dt><dd>{guide.before}</dd></div>
        <div><dt>Now</dt><dd>{guide.after}</dd></div>
        <div className="release-impact-verify"><dt>How to check in Sterling</dt><dd>{guide.verify}</dd></div>
      </dl>
      {!guide.documented&&<p className="release-evidence-note">Limited historical detail: exact earlier behavior and an in-app verification result have not been established for this entry. Section and device labels reflect the recorded wording, not proven compatibility.</p>}
      <h4>{categoryLabel(note.category)} · Recorded technical details</h4>
      <p className="release-technical-title">Commit: {note.title}</p>
      <ul>{note.changes.map((change,i)=><li key={i}>{change}</li>)}</ul>
      {note.media.length>0&&<div className="release-media" aria-label="Release screenshots and GIFs">
        {note.media.map((asset,i)=><a key={i} href={asset.url} target="_blank" rel="noopener noreferrer">
          <img src={asset.url} alt={asset.alt} loading="lazy"/><small>{asset.alt} ↗</small>
        </a>)}
      </div>}
    </div>}
  </article>;
}

export function ChangelogPane(){
  const [history,setHistory]=useState<ReleaseHistory|null>(null);
  const [error,setError]=useState('');
  const [loading,setLoading]=useState(true);
  const [query,setQuery]=useState('');
  const [area,setArea]=useState('All areas');
  const [section,setSection]=useState('All sections');
  const [device,setDevice]=useState('All devices');
  const [category,setCategory]=useState('All changes');
  const [year,setYear]=useState('All dates');
  const [pageSize,setPageSize]=useState(15);
  useEffect(()=>{
    const controller=new AbortController();
    setLoading(true);
    fetch('/sterling-changelog.json',{cache:'no-store',signal:controller.signal})
      .then(async response=>{if(!response.ok)throw Error('Release history unavailable');
        return response.json() as Promise<unknown>;})
      .then(data=>{
        if(!validHistory(data))throw Error('Build manifest does not match this application. Reload to retry.');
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
  // Classify once for the complete built history, including every older entry.
  const indexed=useMemo(()=>notes.map(note=>({note,guide:describeReleaseForUsers(note)})),[notes]);
  const areas=useMemo(()=>['All areas',...new Set(notes.map(note=>note.area))],[notes]);
  const sections=useMemo(()=>['All sections',...new Set(indexed.flatMap(item=>item.guide.sections))],[indexed]);
  const categories=useMemo(()=>['All changes',...new Set(notes.map(note=>note.category))],[notes]);
  const years=useMemo(()=>['All dates',...new Set(notes.map(note=>note.date.slice(0,4)).filter(Boolean))],[notes]);
  const latest=indexed[0];
  const visible=useMemo(()=>{
    const words=query.toLocaleLowerCase().trim();
    return indexed.slice(1).filter(({note,guide})=>
      (area==='All areas'||note.area===area)&&
      (section==='All sections'||guide.sections.includes(section))&&
      (device==='All devices'||(device==='Mobile-related'&&guide.device.startsWith('Mobile'))||
        (device==='Desktop-related'&&guide.device.toLowerCase().includes('desktop'))||
        (device==='Device not specified'&&guide.device==='Device not specified'))&&
      (category==='All changes'||note.category===category)&&
      (year==='All dates'||note.date.startsWith(year))&&
      (!words||[note.title,note.summary,note.area,note.category,note.sha,note.date,
        guide.headline,guide.whatChanged,guide.sections.join(' '),guide.device,
        history?.version||'',note.pr?`#${note.pr}`:'',...(note.issues||[]).map(issue=>`#${issue}`),...note.changes].join(' ').toLocaleLowerCase().includes(words)));
  },[indexed,area,section,device,category,year,query,history?.version]);
  const resetPage=()=>setPageSize(15);
  return <section className="sterling-release-center kite-settings-hub" aria-label="Sterling Changelog">
    <div className="release-container">
      <header className="release-hero">
        <div className="release-eyebrow"><span className="release-live-dot"/> STERLING RELEASE CENTER</div>
        <div className="release-hero-title">
          <div><h2>Changelog</h2><p>Discover new features, improvements, and fixes — from the current build back through Sterling's history.</p></div>
          <div className="release-version" aria-label="Installed application build">
            <small>YOU ARE VIEWING</small><strong><code>{BUILT_SHA==='UNKNOWN'?'Unknown build':BUILT_SHA.slice(0,12)}</code></strong>
            <span>{history?`Sterling v${history.version} · main`:'Build identity from this app'}</span>
          </div>
        </div>
        <div className="release-hero-footer">
          <span><strong>Current build SHA</strong> <code>{BUILT_SHA}</code></span>
          {history&&<span><strong>Built</strong> {dateLabel(history.builtAt)}</span>}
          {history&&<span><strong>History</strong> {history.entries.length.toLocaleString()} commits</span>}
        </div>
      </header>

      {loading&&<div className="release-message" role="status">Loading release history for this build…</div>}
      {error&&<div className="release-message" role="alert">
        <strong>Release history not available</strong><p>{error} Your installed build is <code>{BUILT_SHA}</code>.</p>
        <button type="button" onClick={()=>window.location.reload()}>Reload application</button>
      </div>}

      {history&&<>
        {!history.historyComplete&&<p className="release-history-notice" role="status">
          This build contains only the Git history available at build time. Older commits may be missing from a shallow or exported checkout.
        </p>}
        <div className="release-section-title"><h3>What's new in this build</h3><span>Latest update</span></div>
        {latest&&<ReleaseCard key={latest.note.sha} note={latest.note} guide={latest.guide} current version={history.version}/>}
        <div className="release-history-heading">
          <div><h3>Release history</h3><p>All earlier commits recorded on the <code>main</code> release line, newest first.</p></div>
          <span>{visible.length.toLocaleString()} previous updates</span>
        </div>
        <div className="release-filters">
          <label className="release-search"><span>Search releases</span><input type="search" value={query}
            onChange={e=>{setQuery(e.target.value);resetPage();}}
            placeholder="Search features, PRs, builds or dates…"/></label>
          <label><span>Feature area</span><select value={area} onChange={e=>{setArea(e.target.value);resetPage();}}>
            {areas.map(value=><option key={value}>{value}</option>)}</select></label>
          <label><span>Section</span><select value={section} onChange={e=>{setSection(e.target.value);resetPage();}}>
            {sections.map(value=><option key={value}>{value}</option>)}</select></label>
          <label><span>Device</span><select value={device} onChange={e=>{setDevice(e.target.value);resetPage();}}>
            {['All devices','Mobile-related','Desktop-related','Device not specified'].map(value=><option key={value}>{value}</option>)}</select></label>
          <label><span>Change type</span><select value={category} onChange={e=>{setCategory(e.target.value);resetPage();}}>
            {categories.map(value=><option key={value}>{value}</option>)}</select></label>
          <label><span>Release year</span><select value={year} onChange={e=>{setYear(e.target.value);resetPage();}}>
            {years.map(value=><option key={value}>{value}</option>)}</select></label>
        </div>
        <div className="release-list">
          {visible.slice(0,pageSize).map(({note,guide})=><ReleaseCard key={note.sha} note={note} guide={guide} current={false} version={history.version}/>)}
          {!visible.length&&<p className="release-message">No earlier releases match these filters. Try a broader search.</p>}
        </div>
        {visible.length>pageSize&&<button className="release-show-more" type="button" onClick={()=>setPageSize(n=>n+20)}>
          Show more updates · {visible.length-pageSize} remaining
        </button>}
        <p className="release-disclaimer">Build identifiers are exact Git commit SHAs. Historical dates are commit timestamps, not independent deployment receipts. Times include seconds and the viewer's local timezone when available. The build timestamp records manifest generation, not deployment completion. Branch identifies either the recorded merge source or released <code>main</code> line; no source branch is guessed when unavailable. Plain-English explanations are derived from recorded commit descriptions; exact before/after behavior and UI verification may be unavailable for older commits. Section and device labels are inferred from the commit wording, not verified feature coverage. A device is considered exclusive only when the record explicitly says so.</p>
      </>}
    </div>
  </section>;
}
