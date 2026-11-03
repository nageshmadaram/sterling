import {describe,expect,it} from 'vitest';
import type {ReleaseNote} from '../../../../buildChangelog';
import {parseReleaseLog} from '../../../../buildChangelog';
import {explainRelease} from '../../../../releaseExplanation';

const sample=(overrides:Partial<ReleaseNote>={}):ReleaseNote=>({
  sha:'a'.repeat(40),title:'fix(media): improve station search (#701)',
  date:'2026-11-03T17:00:00+05:30',branch:'main',pr:701,issues:[],
  area:'TV & Radio',category:'Fix',
  summary:'fix(media): improve station search',
  changes:['fix(media): improve station search'],media:[],...overrides,
});

describe('Readable, evidence-bounded release explanations',()=>{
  it('explains PR 464 using its reviewed source without claiming deployment',()=>{
    const guide=explainRelease(sample({pr:464,title:'fix(publisher): explain exact frontend-only compatibility rejection without weakening gate (#464)'}));
    expect(guide.title).toMatch(/Clearer explanations/);
    expect(guide.summary).toMatch(/safety check/);
    expect(guide.points).toHaveLength(3);
    expect(guide.significance).toMatch(/not confirmation/);
    expect(guide.provenance).toBe('reviewed');
  });
  it('does not invent device coverage, a success claim, or verification',()=>{
    const guide=explainRelease(sample({title:'fix(mobile): station search (#701)'}));
    expect(guide.title).not.toMatch(/mobile mentioned|device not specified/i);
    expect(guide.summary).toMatch(/no detailed explanation/);
    expect(guide.points).toEqual([]);
    expect(guide.significance).toBeUndefined();
    expect(guide.provenance).toBe('limited');
  });
  it('turns genuine extra bullet notes into a summary and distinct details',()=>{
    const guide=explainRelease(sample({changes:[
      'Ensure radio search keeps focus after returning to the player',
      'Restore the previous search query when the drawer reopens',
      'Keep the clear button visible in light mode',
    ]}));
    expect(guide.summary).toMatch(/keeps focus/);
    expect(guide.points).toHaveLength(2);
    expect(guide.points[0]).toMatch(/Restore/);
    expect(guide.provenance).toBe('commit');
  });
  it('reads structured, user-written release explanations from the merged commit',()=>{
    const sha='b'.repeat(40);
    const log=sha+'\x5cx1f2026-11-03T17:00:00+05:30\x5cx1ffix(media): queue updates (#702)\x5cx1f'
      +'User summary: The queue remembers where you left off.\x5cn'
      +'User detail: Keep the selected item when switching between TV and Radio.\x5cn'
      +'User detail: Show the current queue item after returning.\x5cn'
      +'Why it matters: Easier to resume playback.\x5cx1e';
    const parsed=parseReleaseLog(log.replace(/\x5cx1f/g,'\x5cx1f').replace(/\x5cx1e/g,'\x5cx1e'));
    expect(parsed).toHaveLength(1);
    const guide=explainRelease(parsed[0]);
    expect(guide.summary).toBe('The queue remembers where you left off.');
    expect(guide.points).toHaveLength(2);
    expect(guide.significance).toBe('Easier to resume playback.');
    expect(guide.provenance).toBe('commit');
  });
});
