import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {describe, expect, it} from 'vitest';

const root = resolve(process.cwd(), '..');
const tv = readFileSync(resolve(root, 'backend/app/media_templates/tv.html'), 'utf8');
const radio = readFileSync(resolve(root, 'backend/app/media_templates/radio.html'), 'utf8');

describe('hosted media startup priority', () => {
  it('starts TV streaming before rebuilding the large related-channel rail', () => {
    const start = tv.indexOf('function playStream(channel, stage = 0)');
    const end = tv.indexOf('function startHlsPlayback(', start);
    const player = tv.slice(start, end);
    expect(player).toContain('requestAnimationFrame(() => {');
    expect(player).toContain('if (playbackGeneration === queueGeneration) renderUpNextQueue(true);');
    expect(player).toContain('startHlsPlayback(channel, video, spinner);');
    expect(player).toContain('if(stage===0)tvUserPaused=false;');
    expect(player).toContain('const queueGeneration = playbackGeneration;');
    expect(player.indexOf('requestAnimationFrame(() => {')).toBeLessThan(player.indexOf('startHlsPlayback(channel, video, spinner);'));
  });

  it('does not block first radio sound on the remote station catalog', () => {
    const boot = radio.slice(
      radio.indexOf('function bootRadioApplication()'),
      radio.indexOf('// Start only after host preferences hydrate'),
    );
    expect(boot.indexOf('attemptBootAutoplay(bootStation)')).toBeGreaterThan(-1);
    expect(boot.indexOf('initRadioDirectory();')).toBeGreaterThan(boot.indexOf('attemptBootAutoplay(bootStation)'));
    expect(radio).toContain('if (radioBooted && radioHostActive && radioCatalog) void radioCatalog.load();');
    expect(radio).toContain('liveSyncDurationCount: 2');
    expect(radio).toContain('audio.paused || audio.readyState < 2');
    expect(radio).toContain('Browser autoplay policy is not a broken stream');
  });
});

describe('mobile TV/Radio touch availability during media startup', () => {
  it.each(['tv', 'radio'] as const)('does not globally inhibit the %s player while its iframe initializes', kind => {
    const file = readFileSync(resolve(root, 'frontend/src/components', kind, kind === 'tv' ? 'TvWorkspace.tsx' : 'RadioWorkspace.tsx'), 'utf8');
    expect(file).toContain('useStartupPending(false)');
    expect(file).toContain("pointerEvents:'none'");
    expect(file).toContain('allow-scripts');
    expect(file).toContain('allow-forms');
  });
  it('keeps the mobile search portal above both interactive iframe surfaces', () => {
    const css = readFileSync(resolve(root, 'frontend/src/components/media/MediaHeaderControls.css'), 'utf8');
    expect(css).toContain('position:fixed!important;inset:0!important');
    expect(css).not.toMatch(/sterling-media-search-open\s+\.workspace-media\s+iframe\s*\{\s*pointer-events\s*:\s*none/);
  });
});

describe('mobile list work stays bounded while scrolling',()=>{
  it('caps radio badge creation to a short scroll frame and avoids far-offscreen preloads',()=>{
    const js=readFileSync(resolve(root,'frontend/media/radio-home.js'),'utf8');
    expect(js).toContain('const end=performance.now()+3');
    expect(js).toContain('(!drawn||performance.now()<end)');
    expect(js).toContain("rootMargin:'140px 160px'");
    expect(js).toContain("rootMargin:'0px 180px 0px 0px'");
  });
  it('loads the frontend-only player priority patch before synchronous template handlers run',()=>{
    const js=readFileSync(resolve(root,'frontend/media/stream-health.js'),'utf8');
    const css=readFileSync(resolve(root,'frontend/media/experience.css'),'utf8');
    expect(js).toContain('installMobileScrollPriority();');
    expect(js).toContain("if(event.target!==scroller)return");
    expect(js).toContain('event.stopPropagation();');
    expect(js).toContain('if(!frame)frame=requestAnimationFrame(paint);');
    expect(css).toContain('content-visibility:auto;');
    expect(css).toContain('contain-intrinsic-size:auto 285px;');
  });
});
