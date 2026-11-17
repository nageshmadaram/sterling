import {describe,expect,it} from 'vitest';
import {createReleaseHistory,parseReleaseLog} from '../../../../buildChangelog';
import {NAV_OPTIONS,normalizeExperienceOptions,orderedNavigation} from '../../../store/useExperienceOptions';

const latest='a'.repeat(40),older='b'.repeat(40);
const log=[
  latest+'\x1f2026-10-30T10:00:00+05:30\x1ffeat(media): release TV and Radio controls (#321)\x1f* Delist shortcut beside Queue\n* Save user preference\n!\x1e',
  older+'\x1f2026-10-29T12:00:00+05:30\x1ffix(mobile): stop unintentional player close (#319)\x1f* No swipe-to-minimize\x1e',
].join('\n');

describe('build-bound complete Changelog manifest',()=>{
  it('parses first-parent commits with genuine dates, PR links, branch and details',()=>{
    const entries=parseReleaseLog(log);
    expect(entries).toHaveLength(2);
    expect(entries[0]).toMatchObject({sha:latest,branch:'main',pr:321,area:'TV & Radio',category:'Feature'});
    expect(entries[0].changes).toEqual(['Delist shortcut beside Queue','Save user preference']);
    expect(entries[1].pr).toBe(319);
    expect(entries[1].date).toBe('2026-10-29T12:00:00+05:30');
  });
  it('joins hard-wrapped bullet lines instead of cutting them mid-sentence',()=>{
    const [entry]=parseReleaseLog(latest+'\x1f2026-10-30T10:00:00+05:30\x1ffix(auth): sign-in (#516)\x1f- Telegram initData is only valid for an\n  hour and renews only when the desk is\n  reopened.\n- Second point\n\nTrailing paragraph\x1e');
    expect(entry.changes).toEqual(['Telegram initData is only valid for an hour and renews only when the desk is reopened.','Second point']);
  });
  it('recovers a feature branch only from a recorded GitHub merge subject',()=>{
    const release=parseReleaseLog(
      latest+'\x1f2026-10-30T10:00:00+05:30\x1fMerge pull request #321 from nageshmadaram/design/terminal-event-console-20261030\x1fTerminal Redesign\n* Compact terminal rows\x1e'
    );
    expect(release[0].sourceBranch).toBe('design/terminal-event-console-20261030');
    expect(release[0].title).toBe('Terminal Redesign (#321)');
    expect(release[0].pr).toBe(321);
  });
  it('captures complete first-parent history and pins the current built SHA',()=>{
    const commands:string[][]=[];
    const history=createReleaseHistory(latest,'0.1.0',args=>{
      commands.push(args);
      return args[0]==='log'?log:'false\n';
    },()=> '2026-10-30T12:00:00+05:30');
    expect(commands[0]).toContain('--first-parent');
    expect(commands[0]).toContain(latest);
    expect(history).toMatchObject({schema:1,buildSha:latest,version:'0.1.0',historyComplete:true,historySource:'first-parent-git'});
    expect(history.entries.map(entry=>entry.sha)).toEqual([latest,older]);
  });
  it('flags shallow and git-less histories instead of inventing missing releases',()=>{
    const partial=createReleaseHistory(latest,'0.1.0',args=>args[0]==='log'?log:'true\n');
    expect(partial.historyComplete).toBe(false);
    const fallback=createReleaseHistory(latest,'0.1.0',()=>{throw Error('git unavailable')});
    expect(fallback.historyComplete).toBe(false);
    expect(fallback.entries).toHaveLength(1);
    expect(fallback.entries[0].sha).toBe(latest);
    expect(fallback.entries[0].date).toBe(''); // A build clock is not a missing Git commit clock.
  });
});

describe('Changelog navigation stays immediately after Help',()=>{
  it('inserts it into old saved preferences without hiding or displacing other destinations',()=>{
    const opts=normalizeExperienceOptions({navOrder:['help','orders','dashboard'],navHidden:['changelog','help','astro']});
    expect(opts.navHidden).toEqual(['astro']);
    expect(opts.navOrder[opts.navOrder.indexOf('help')+1]).toBe('changelog');
    const items=NAV_OPTIONS.map(([id,label])=>({id,label}));
    const visible=orderedNavigation(items,opts);
    expect(visible[visible.findIndex(item=>item.id==='help')+1].id).toBe('changelog');
    expect(visible.some(item=>item.id==='orders')).toBe(true);
    expect(visible.some(item=>item.id==='astro')).toBe(false);
  });
});


it('uses the authored user summary instead of exposing a tracking field as a merge title',()=>{
  const raw=latest+'\x1f2026-11-16T10:00:00+05:30\x1fMerge pull request #689 from nageshmadaram/release\x1fTodo ID: 138ac4765d08\nUser summary: Restore login controls and exact Kite orange.\nUser detail: Keep the paste icon in the code field.\x1e';
  const note=parseReleaseLog(raw)[0];
  expect(note.title).toBe('Restore login controls and exact Kite orange. (#689)');
  expect(note.title).not.toContain('Todo ID');expect(note.userDetails).toHaveLength(1);
});
