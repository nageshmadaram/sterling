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

describe('Release notes',()=>{
  it('shows the installed build, sentence-case titles and links without a marketing hero',async()=>{
    render(<ChangelogPane/>);
    expect(await screen.findByRole('heading',{name:'Better Radio controls'})).toBeInTheDocument();
    expect(screen.getByRole('heading',{name:'Release notes'})).toBeInTheDocument();
    expect(screen.queryByRole('region',{name:'Release Control'})).toBeNull();
    expect(screen.getByLabelText('Installed application build')).toHaveTextContent(sha==='unknown'?'unknown':sha.slice(0,12));
    expect(screen.getByRole('heading',{name:'Terminal clarity'})).toBeInTheDocument();
    expect(screen.queryByText(/What's new in Sterling/)).toBeNull();
    expect(screen.getByText('Installed')).toBeInTheDocument();
    expect(screen.getByRole('link',{name:'Pull request #321'})).toHaveAttribute('href','https://github.com/nageshmadaram/sterling/pull/321');
    expect(fetch).toHaveBeenCalledWith('/sterling-changelog.json',expect.objectContaining({cache:'no-store'}));
  });

  it('groups releases by day',async()=>{
    render(<ChangelogPane/>);
    await screen.findByRole('heading',{name:'Better Radio controls'});
    const days=document.querySelectorAll('.rn-day');
    expect(days).toHaveLength(2);
    expect(days[0]).toHaveTextContent('Better Radio controls');
    expect(days[1]).toHaveTextContent('Terminal clarity');
  });

  it('filters by type, area and search, and clears filters',async()=>{
    render(<ChangelogPane/>);
    await screen.findByRole('heading',{name:'Terminal clarity'});
    fireEvent.click(screen.getByRole('button',{name:'Fixes'}));
    expect(screen.queryByRole('heading',{name:'Better Radio controls'})).toBeNull();
    expect(screen.getByRole('heading',{name:'Terminal clarity'})).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button',{name:'All'}));
    fireEvent.change(screen.getByLabelText('Area'),{target:{value:'TV & Radio'}});
    expect(screen.queryByRole('heading',{name:'Terminal clarity'})).toBeNull();
    fireEvent.change(screen.getByLabelText('Search release notes'),{target:{value:'not-present'}});
    expect(screen.getByText('No release notes match.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button',{name:'Show all'}));
    expect(screen.getByRole('heading',{name:'Terminal clarity'})).toBeInTheDocument();
  });

  it('refuses notes from another build',async()=>{
    vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:true,json:async()=>({...manifest,buildSha:'c'.repeat(40)})}));
    render(<ChangelogPane/>);
    expect(await screen.findByText(/These release notes belong to a different version/)).toBeInTheDocument();
    expect(screen.queryByText('Installed')).toBeNull();
  });
});
