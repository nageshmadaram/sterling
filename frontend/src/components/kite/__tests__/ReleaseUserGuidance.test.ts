import {describe,expect,it} from 'vitest';
import type {ReleaseNote} from '../../../../buildChangelog';
import {describeReleaseForUsers} from '../../../../releaseUserGuidance';

const sample=(title:string,changes:string[]=[]):ReleaseNote=>({
  sha:'a'.repeat(40),title,summary:title,changes,date:'2026-10-30T10:00:00+05:30',
  branch:'main',sourceBranch:undefined,pr:326,issues:[],area:'General',
  category:'Fix',media:[],
});

describe('Evidence-bounded, user-facing changelog guide for the entire history',()=>{
  it('explains a documented UI fix with before, after and device-specific verification',()=>{
    const guide=describeReleaseForUsers(sample(
      'fix(media): light-theme TV/Radio search fields, suggestions and mobile overlay (#326)'
    ));
    expect(guide.sections).toContain('UI & Navigation');
    expect(guide.sections).toContain('TV & Radio');
    expect(guide.device).toBe('Mobile + desktop');
    expect(guide.before).toMatch(/remain dark/i);
    expect(guide.after).toMatch(/Light theme colors/i);
    expect(guide.verify).toMatch(/on a phone/i);
    expect(guide.documented).toBe(true);
  });
  it('does not invent historical before/after claims when commit notes omit them',()=>{
    const guide=describeReleaseForUsers(sample('fix(workspace): Terminal clarity (#320)',['Reduced log clutter']));
    expect(guide.sections).toContain('UI & Navigation');
    expect(guide.whatChanged).toBe('Reduced log clutter.');
    expect(guide.before).toBe('Not described in the available commit history.');
    expect(guide.verify).toMatch(/not recorded/i);
    expect(guide.documented).toBe(false);
  });
  it('distinguishes mobile only from simply mentioning a phone',()=>{
    expect(describeReleaseForUsers(sample('fix(mobile): mobile-only player back action')).device).toBe('Mobile only');
    expect(describeReleaseForUsers(sample('fix(mobile): player back action')).device).toBe('Mobile mentioned');
    expect(describeReleaseForUsers(sample('fix(media): player on desktop')).device).toBe('Desktop mentioned');
    expect(describeReleaseForUsers(sample('fix(media): TV on desktop and mobile')).device).toBe('Mobile + desktop mentioned');
    expect(describeReleaseForUsers(sample('chore: tidy release docs')).device).toBe('Device not specified');
  });
  it('gives infrastructure changes no invented UI verification path',()=>{
    const guide=describeReleaseForUsers(sample('ci: reduce build cache usage'));
    expect(guide.sections).toContain('Deployment & Updates');
    expect(guide.verify).toMatch(/may not produce a visible UI difference/i);
    expect(guide.before).toMatch(/Not described/i);
  });
  it('uses explicitly documented before, after, and how-to-check fields when supplied',()=>{
    const note=sample('feat(media): improve radio controls',[
      'Before: The queue was not visible on the radio screen',
      'After: The queue is visible beside playback',
      'How to check: Open Radio and tap Queue',
      'What changed: Radio users can now view the queue',
    ]);
    const guide=describeReleaseForUsers(note);
    expect(guide.before).toBe('The queue was not visible on the radio screen.');
    expect(guide.after).toBe('The queue is visible beside playback.');
    expect(guide.verify).toBe('Open Radio and tap Queue.');
    expect(guide.whatChanged).toBe('Radio users can now view the queue.');
    expect(guide.documented).toBe(true);
  });
  it('covers an older release using the same guide format as the current build',()=>{
    const old=sample('feat(radio): enable queue favorites (#101)',['Add favorites to the radio queue']);
    old.sha='b'.repeat(40);
    old.date='2025-04-02T01:02:03Z';
    const guide=describeReleaseForUsers(old);
    expect(guide.headline).toMatch(/^Added:/);
    expect(guide.sections).toContain('TV & Radio');
    expect(guide.whatChanged).toMatch(/favorites/i);
    expect(guide.device).toBe('Device not specified');
  });
});
