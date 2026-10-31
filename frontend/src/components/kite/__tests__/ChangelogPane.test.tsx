import React from 'react';
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {ChangelogPane} from '../ChangelogPane';

const sha=String(import.meta.env.VITE_BUILD_SHA||'UNKNOWN').toLowerCase();
const previous='b'.repeat(40);
const manifest={
  schema:1,buildSha:sha,version:'0.1.0',builtAt:'2026-10-30T08:00:00Z',
  branch:'main',historyComplete:true,historySource:'first-parent-git',
  entries:[
    {sha,title:'feat(media): Better Radio controls (#321)',summary:'Better Radio controls',
      date:'2026-10-30T07:00:00Z',branch:'main',pr:321,area:'TV & Radio',category:'Feature',
      changes:['Delist shortcut','Smooth playback'],media:[]},
    {sha:previous,title:'fix(workspace): Terminal clarity (#320)',summary:'Terminal clarity',
      date:'2026-10-29T07:00:00Z',branch:'main',pr:320,area:'Workspace',category:'Fix',
      changes:['Reduced log clutter'],media:[]},
  ],
};
beforeEach(()=>vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:true,json:async()=>manifest})));
afterEach(()=>{cleanup();vi.unstubAllGlobals();});

describe('Sterling release center',()=>{
  it('shows the exact installed build, latest card, PR link and older history',async()=>{
    render(<ChangelogPane/>);
    expect(screen.getByLabelText('Installed application build')).toHaveTextContent(sha.slice(0,12));
    expect(await screen.findByRole('heading',{name:'Changelog'})).toBeInTheDocument();
    expect(await screen.findByRole('heading',{name:/Better Radio controls/})).toBeInTheDocument();
    expect(screen.getByText('Latest · Current build')).toBeInTheDocument();
    expect(screen.getByRole('link',{name:'PR #321 ↗'})).toHaveAttribute('href','https://github.com/nageshmadaram/sterling/pull/321');
    expect(screen.getByText('Delist shortcut')).toBeInTheDocument();
    expect(screen.getByRole('heading',{name:/Terminal clarity/})).toBeInTheDocument();
    expect(fetch).toHaveBeenCalledWith('/sterling-changelog.json',expect.objectContaining({cache:'no-store'}));
  });
  it('filters older releases by feature, date and search, while keeping current build visible',async()=>{
    render(<ChangelogPane/>);
    await screen.findByRole('heading',{name:/Terminal clarity/});
    fireEvent.change(screen.getByLabelText('Feature area'),{target:{value:'TV & Radio'}});
    expect(screen.queryByRole('heading',{name:/Terminal clarity/})).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Feature area'),{target:{value:'All areas'}});
    fireEvent.change(screen.getByLabelText('Release year'),{target:{value:'2026'}});
    expect(screen.getByRole('heading',{name:/Terminal clarity/})).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Search releases'),{target:{value:'not-present'}});
    expect(screen.getByText(/No earlier releases match/)).toBeInTheDocument();
    expect(screen.getByRole('heading',{name:/Better Radio controls/})).toBeInTheDocument();
  });
  it('explains current and historical releases in user language and places View source next to Reference',async()=>{
    render(<ChangelogPane/>);
    await screen.findByRole('heading',{name:/Better Radio controls/});
    const current=document.querySelector('.release-card-current') as HTMLElement;
    expect(current).toHaveTextContent('Devices');
    expect(current).toHaveTextContent('Earlier');
    expect(current).toHaveTextContent('Now');
    expect(current).toHaveTextContent('How to check in Sterling');
    expect(current.querySelector('.release-reference-links')).toHaveTextContent('PR #321');
    expect(current.querySelector('.release-reference-links a[href$="/commit/'+sha+'"]')).toHaveTextContent('View source');
    expect(current.querySelector('.release-card-actions')).not.toHaveTextContent('View source');
    const previousCard=document.querySelector('.release-list .release-card') as HTMLElement;
    fireEvent.click(previousCard.querySelector('button')!);
    expect(previousCard).toHaveTextContent('Not described in the available commit history');
    expect(previousCard).toHaveTextContent('Exact UI verification steps were not recorded');
    expect(previousCard.querySelector('.release-reference-links')).toHaveTextContent('View source');
  });
  it('filters all historical entries by section and by device evidence',async()=>{
    const mobile='c'.repeat(40);
    vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:true,json:async()=>({
      ...manifest,entries:[...manifest.entries,{
        ...manifest.entries[1],sha:mobile,
        title:'fix(mobile): mobile-only player back control (#319)',
        summary:'mobile-only player back control',pr:319,area:'TV & Radio',
        changes:['Correct phone back navigation'],
      }],
    })}));
    render(<ChangelogPane/>);
    await screen.findByRole('heading',{name:/Terminal clarity/});
    fireEvent.change(screen.getByLabelText('Section'),{target:{value:'TV & Radio'}});
    expect(screen.getByRole('heading',{name:/mobile-only player back control/i})).toBeInTheDocument();
    expect(screen.queryByRole('heading',{name:/Terminal clarity/})).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Section'),{target:{value:'All sections'}});
    fireEvent.change(screen.getByLabelText('Device'),{target:{value:'Mobile-related'}});
    expect(screen.getByRole('heading',{name:/mobile-only player back control/i})).toBeInTheDocument();
    expect(screen.queryByRole('heading',{name:/Terminal clarity/})).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Device'),{target:{value:'Device not specified'}});
    expect(screen.getByRole('heading',{name:/Terminal clarity/})).toBeInTheDocument();
    expect(screen.queryByRole('heading',{name:/mobile-only player back control/i})).not.toBeInTheDocument();
  });
  it('renders local commit and build times with seconds and timezone across history',async()=>{
    render(<ChangelogPane/>);
    await screen.findByRole('heading',{name:/Better Radio controls/});
    const localTimestamp=(value:string)=>new Date(value).toLocaleString(undefined,{
      day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',
      second:'2-digit',hourCycle:'h23',timeZoneName:'short',
    });
    expect(document.querySelector('.release-hero-footer')).toHaveTextContent(localTimestamp(manifest.builtAt));
    expect(document.querySelector('.release-card-current .release-card-date')).toHaveTextContent(localTimestamp(manifest.entries[0].date));
    expect(document.querySelector('.release-card-current .release-card-meta')).toHaveTextContent(localTimestamp(manifest.entries[0].date));
    expect(document.querySelector('.release-list .release-card-date')).toHaveTextContent(localTimestamp(manifest.entries[1].date));
  });
  it('does not assign an invented commit time when history lacks it',async()=>{
    vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:true,json:async()=>({
      ...manifest,entries:[{...manifest.entries[0],date:''}],
    })}));
    render(<ChangelogPane/>);
    await screen.findByRole('heading',{name:/Better Radio controls/});
    expect(document.querySelector('.release-card-current .release-card-date')).toHaveTextContent('Date unavailable');
    expect(document.querySelector('.release-card-current .release-card-meta')).not.toHaveTextContent('(commit)');
  });
  it('refuses a manifest from another build instead of displaying stale notes',async()=>{
    vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:true,json:async()=>({...manifest,buildSha:previous})}));
    render(<ChangelogPane/>);
    expect(await screen.findByRole('alert')).toHaveTextContent('Build manifest does not match');
    expect(screen.queryByText('Latest · Current build')).not.toBeInTheDocument();
  });
});
