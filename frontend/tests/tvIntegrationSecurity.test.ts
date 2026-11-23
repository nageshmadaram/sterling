import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

// This Node-based security inspection stays outside src/, because the
// browser-only frontend tsconfig intentionally excludes Node globals.
// Vitest runs from the frontend package directory.
const tvPage = readFileSync(resolve(process.cwd(), '../backend/app/media_templates/tv.html'), 'utf8');
const nginx = readFileSync(resolve(process.cwd(), 'nginx.conf'), 'utf8');
const gateway = readFileSync(resolve(process.cwd(), '../scripts/serve_frontend.mjs'), 'utf8');
const latestTv = readFileSync(resolve(process.cwd(), '../sterling-iptv/sterling-iptv.html'), 'utf8');
const originalKiteCss = readFileSync(resolve(process.cwd(), 'src/styles/terminal.css'), 'utf8');
const spectrumSpacingCss = readFileSync(resolve(process.cwd(), 'src/styles/globals.css'), 'utf8');

describe('Sterling TV static integration safety', () => {

  it('keeps user-configured KITE home, mobile search and ticker visible',()=>{
    const page=readFileSync(resolve(process.cwd(),'src/pages/SimpleTerminal.tsx'),'utf8');
    expect(page).toContain('className="sterling-home-button workspace-wordmark"');
    expect(page).toContain("aria-label={kiteOnly ? 'SterlingHQ choose workspace' : navOptions.spectrumVisible.kite ? 'SterlingHQ Home' : 'SterlingHQ configured home'}");
    expect(page).toContain('onClick={openFromLogo}');
    expect(page).toContain('aria-label="Close page and return to configured home"');
    expect(page).toContain('onClick={goHome}');
    expect(page).toContain("useKiteSettings.getState().defaultSection || 'dashboard'");
    expect(page).not.toContain('id="kite-session-status"');
    expect(page).toContain('id="sterling-mobile-header-actions"');
    expect(spectrumSpacingCss).not.toContain('.workspace-market-strip:not([data-page="dashboard"]) { display:none; }');
    expect(spectrumSpacingCss).not.toContain('.mobile-pane-host .kite-ticker-strip { display:none; }');
  });

  it('does not splice untrusted playlists into executable inline handlers',()=>{
    for(const html of [tvPage,latestTv]) {
      expect(html).toContain('function escapeJsAttr(str)');
      expect(html).toContain('return escapeHtml(JSON.stringify(String(str ?? \'\')));');
      expect(html).not.toContain("'\${escapeAttr(");
      expect(html).toContain("playbackGeneration===generation");
      expect(html).toContain("url.protocol==='https:'");
    }
  });

  it('preserves Radio zero volume and rejects stale remote search results',()=>{
    const radio=readFileSync(resolve(process.cwd(),'../backend/app/media_templates/radio.html'),'utf8');
    expect(radio).toContain('const requested=Number.isFinite(appConfig.volume)?appConfig.volume:0.85;');
    expect(radio).toContain('searchRevision++;searchAbort?.abort();searchAbort=null;');
    expect(radio).toContain("typeof s.url_resolved==='string'");
    expect(radio).toContain('artworkLookupInFlight');
    expect(radio).toContain('playbackRevision===revision');
    expect(radio).toContain('const generation=playbackRevision;');
    expect(radio).toContain('if(generation!==playbackRevision||!activeStream');
    expect(radio).toContain('syncPlayerUI(stationEmblem,!overrideUrl)');
    expect(radio).toContain('if (resetStationMetadata || !isPlaying)');
    expect(radio).toContain('stationArtworkInflight<2');
    expect(radio).toContain('catalogItems.slice(0,16)');
    expect(radio).toContain('scheduleStationArtworkPaint()');
    expect(radio).toContain('const artist=norm(item.artistName)');
    expect(radio).toContain('if (radioBooted) {');
  });

  it('guards mobile IPTV fullscreen, search dismissal, user audio choice and queue',()=>{
    expect(tvPage).toContain('lastFullscreenGestureAt');
    expect(tvPage).toContain('video.muted = preferredTvMuted;');
    expect(tvPage).not.toContain('video.muted = !userHasInteractedWithAudio');
    expect(tvPage).toContain('function clearSelectionSearch()');
    expect(tvPage).not.toContain('function setScrollPip(value)');
    expect(tvPage).not.toContain('if(Boolean(value)===wasFloating)return;');
    expect(tvPage).toContain("document.getElementById('mobile-sticky-player-wrap')");
    expect(tvPage).toContain("view==='home')renderHome()");
    expect(tvPage).toContain("if(searchInputEl.value.trim())clearSelectionSearch()");
    expect(tvPage).toContain("'backdrop','Player background: black / auto'");
    // The expanded player never minimizes on swipe-down; only the compact
    // player reopens Now Playing on swipe-up.
    expect(tvPage).not.toContain("installPlayerSwipes(now,dir=>");
    expect(tvPage).toContain("if(dy< -100&&Math.abs(dx)<Math.abs(dy)/2&&!expanded)setExpanded(true);");
  });

  it('isolates Radio dialogs and restores mobile tuner, search and album identity art',()=>{
    const radio=readFileSync(resolve(process.cwd(),'../backend/app/media_templates/radio.html'),'utf8');
    expect(radio).toContain('function openMobileTuner()');
    expect(radio).toContain('function syncRadioModalState()');
    expect(radio).toContain('radio-modal-open');
    expect(radio).toContain('aria-label="Open radio tuner"');
    expect(radio).toContain('function closeMobileSheet()');
    expect(radio).toContain('clearAllSearches();');
    expect(radio).toContain('getStationIdentityThumbnail');
    expect(radio).toContain("stationBadgeCache[keys[0]]");
    expect(radio).toContain('RADIO_MIRRORS');
  });
  it('ships local media styles and original glyph icons without runtime Tailwind or bundled fonts',()=>{
    const radio=readFileSync(resolve(process.cwd(),'../backend/app/media_templates/radio.html'),'utf8');
    for(const page of [tvPage,radio]) {
      expect(page).toContain('href="/media/interface.css"');
      // Sterling Glyphs load before the utilities so text-*/w-*/h-* sizing still applies to them.
      expect(page.indexOf('<link rel="stylesheet" href="/media/glyphs.css">')).toBeGreaterThan(-1);
      expect(page.indexOf('href="/media/glyphs.css"')).toBeLessThan(page.indexOf('<link rel="stylesheet" href="/media/interface.css">'));
      // No icon font or bundled typeface: the players use the device's own fonts.
      expect(page).not.toMatch(/href="\/media\/(fonts|icons)\.css"/);
      expect(page).not.toMatch(/\bfa-(solid|regular|brands)\b/);
      expect(page).not.toMatch(/'Inter'|\bfont-family:\s*Inter\b|JetBrains Mono|'Circular'|SF Pro Display/);
      expect(page).not.toContain('src="https://cdn.tailwindcss.com"');
    }
    expect(gateway).toContain("style-src 'self' 'unsafe-inline'");
    // No third-party font host: the app uses the device's own fonts.
    expect(gateway).toContain("font-src 'self' data:;");
    expect(gateway).not.toMatch(/fonts\.(googleapis|gstatic)\.com/);
    expect(readFileSync(resolve(process.cwd(),'public/media/interface.css'),'utf8')).toContain('.flex');
    const glyphs=readFileSync(resolve(process.cwd(),'public/media/glyphs.css'),'utf8');
    expect(glyphs).toContain('.sg{display:inline-block;width:1em;height:1em;');
    for(const name of ['play','pause','skip-next','skip-previous','volume','volume-off','heart','surprise','echo-mark','space-mark'])
      expect(glyphs).toContain(`.sg-${name}{--sg:url("data:image/svg+xml,`);
    expect(glyphs).not.toMatch(/@font-face|woff2?|base64/);
  });
  it('embeds the same mobile UI assets in the standalone and published players', () => {
    for (const file of ['mobile.css','mobile.js']) {
      const asset = readFileSync(resolve(process.cwd(), 'tv-mobile', file), 'utf8');
      expect(tvPage).toContain(asset);
      expect(latestTv).toContain(asset);
    }
  });

  it('ships the current IPTV design and controls rather than a stale player copy', () => {
    const title = (html: string) => html.match(/<title>(.*?)<\/title>/)?.[1];
    expect(title(tvPage)).toBe(title(latestTv));
    expect(title(tvPage)).toBe('Sterling TV');
    for (const id of ['audio-eq-popover', 'pip-drag-header', 'pip-resize-handle']) {
      expect(latestTv).toContain(`id="${id}"`);
      expect(tvPage).toContain(`id="${id}"`);
    }
  });
  it('serves a distinct streaming document instead of injecting its scripts into trading', () => {
    expect(tvPage).toContain('id="video-player"');
    expect(tvPage).toContain('id="source-manager-modal"');
    expect(tvPage).toContain('id="tv-tools-reveal"');
    expect(tvPage).toContain("type:'sterling.tv.ready'");
    expect(tvPage).toContain('window.top === window.self');
    expect(tvPage).not.toContain('localStorage.getItem(');
    expect(tvPage).not.toContain('localStorage.setItem(');
  });

  it('includes newly pushed v14 IPTV channels, startup settings and mobile tools', () => {
    expect(tvPage).toContain('streamos_startup_channel_v14');
    expect(tvPage).toContain('streamos_sources_v14');
    expect(tvPage).toContain('playStream(getStartupChannelObject(),0)');
    expect(tvPage).toContain('toggleEmbeddedTvTools');
    expect(tvPage).toContain('toggleHoverPreviewAudio');
    expect(tvPage).toContain("type:'sterling.tv.ready'");
  });

  it('spaces adjacent KITE and TV underlines without restyling original KITE', () => {
    expect(spectrumSpacingCss).toContain('margin-inline-start: 10px');
    expect(spectrumSpacingCss).toContain('.mobile-view-toggle.unified-view-toggle');
    expect(originalKiteCss).not.toContain('sterling-spectrum-tabs');
  });

  it('keeps original KITE green/amber underline and scopes active-TV underline', () => {
    expect(spectrumSpacingCss).toContain('border-bottom:2px solid var(--k-green)');
    expect(spectrumSpacingCss).toContain('[aria-checked=false]{color:var(--k-warn);border-bottom-color:var(--k-amber)}');
    expect(spectrumSpacingCss).toContain('[aria-current="page"]');
    expect(spectrumSpacingCss).toContain('border-bottom-color: transparent');
    expect(spectrumSpacingCss).toContain('data-testid="spectrum-simulation-tab"');
    expect(originalKiteCss).not.toContain('sterling-spectrum-tabs');
  });

  it('supports mobile native HLS, blocked autoplay retry and reliable hydration', () => {
    expect(tvPage).toContain('id="tv-mobile-play"');
    expect(tvPage).toContain('function resumeTvPlayback()');
    expect(tvPage).toContain("typeof Hls !== 'undefined'");
    expect(tvPage).toContain('function startNativeHlsPlayback(');
    expect(tvPage).toContain('preferNativeHls(video)');
    expect(tvPage).toContain('showTvPlaybackPrompt(');
    expect(tvPage).toContain('const readyTimer=setInterval(');
    expect(tvPage).toContain('clearInterval(readyTimer)');
    expect(tvPage).not.toContain('PROXY_RELAYS');
  });

  it('never automatically sends the operator playlist URL to public proxy services', () => {
    expect(tvPage).not.toContain('corsproxy.io');
    expect(tvPage).not.toContain('api.allorigins.win');
    expect(tvPage).not.toContain('PROXY_RELAYS');
    expect(tvPage).not.toContain('98% Match');
    expect(tvPage).not.toContain('programme times are illustrative');
  });

  it('shows only backend XMLTV listings in the EPG rail and guide sheet, never invented schedules', () => {
    // Rows come from the shared stream-health guide cache; without listings the
    // channel is labelled as a live broadcast with an honest status.
    expect(tvPage).toContain('window.SterlingStreamHealth?.cachedProgrammeGuide?.(ch)');
    expect(tvPage).toContain("'No programme schedule published'");
    expect(tvPage).toContain("window.addEventListener('sterling-programme-guide'");
    expect(tvPage).not.toContain('Programme listings appear only when supplied by the broadcaster');
    expect(tvPage).not.toMatch(/EPG_TEMPLATES\[/);
  });

  it('retires unguarded static player documents at the actual gateway', () => {
    expect(gateway).toContain('res.writeHead(410');
    expect(gateway).toContain("/^\\/api\\/v1\\/media\\/(tv|radio)\\/document$/");
    expect(gateway).toContain("frame-ancestors 'self'");
  });
  it('keeps Nginx static documents retired and serves the authenticated launcher',()=>{
    expect(nginx).toContain('return 410;');
    expect(nginx).toContain('location = /tv { rewrite ^ /index.html last; }');
    expect(nginx).not.toContain('sandbox allow-scripts allow-same-origin');
  });
});
