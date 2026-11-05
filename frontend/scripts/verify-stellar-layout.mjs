import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import path from 'node:path';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const read=relative=>readFileSync(path.join(root,relative),'utf8');
const router=read('src/pages/WorkspaceRouter.tsx');
const home=read('src/components/stellar/StellarHome.tsx');
const rail=read('src/components/stellar/StellarRail.tsx');
const chooser=read('src/components/WorkspaceChooser.tsx');
const kite=read('src/pages/SimpleTerminal.tsx');
const media=read('src/pages/MediaWorkspace.tsx');
const entry=read('src/main.tsx');
const css=read('src/styles/stellarLayout.css');
const tests=read('e2e/theme-contrast.spec.ts');
const playerMaterialCss=read('public/media/color-scheme.css');
const playerMaterialTest=read('e2e/media/stellar-material.spec.ts');
const radioTemplate=read('../backend/app/media_templates/radio.html');
const tvTemplate=read('../backend/app/media_templates/tv.html');
const mobilePalette=read('../mobile/src/styles/theme.ts');
const mobileTabs=read('../mobile/app/(tabs)/_layout.tsx');
const mobileMarkets=read('../mobile/app/(tabs)/index.tsx');
const mobileSettings=read('../mobile/app/(tabs)/settings.tsx');
const mobileHeader=read('../mobile/src/components/Header.tsx');

assert.ok(entry.includes("import './styles/stellarLayout.css'"),'Structural stylesheet not installed');
assert.ok(router.includes("import { StellarHome }") && router.includes('<StellarHome'),
  'Landing route must compose the actual redesigned hub');
assert.ok(router.includes('const availableWorkspaces = FEATURES.filter(feature =>'),
  'Navigation must derive from the authorized feature grants');
assert.ok(router.includes('session?.features[feature]') &&
  router.includes('session?.visibility?.[feature] !== false'),
  'Never expose hidden or ungranted workspace routes in the primary navigation');
assert.ok(router.includes("!!session?.features[current] && session?.visibility?.[current] !== false") &&
  router.includes("!allowed && FEATURES.includes(current as Feature) && session.visibility?.[current as Feature] === false"),
  'Direct workspace routes must reject hidden-but-granted workspaces');
assert.ok(router.includes("isActiveStellarAppearance(appearance.preset, theme)") &&
  router.includes('const showStellarRail = stellarLayout && !!session') &&
  router.includes('(availableWorkspaces.length > 0 || session.administrator)'),
  'Only authorized, non-empty Stellar navigation may activate');
assert.ok(chooser.includes('chooser-card-ordinal') &&
  chooser.includes('stellar-chooser-card-action'),
  'Workspace cards must have the new structured content hierarchy');
const homeGrid=css.split('.stellar-home-directory .chooser-options {')[1]?.split('}')[0]??'';
assert.ok(homeGrid.includes('grid-auto-rows:minmax(190px,auto)') &&
  !homeGrid.includes('grid-template-rows:repeat(2'),
  'Home grid must not reserve a phantom row when Kite is hidden');

for(const marker of ['stellar-home-hero','stellar-home-directory','stellar-home-sidebar',
  'stellar-home-hero-facts','stellar-guide-steps']){
  assert.ok(home.includes(marker),'New Home composition missing '+marker);
  assert.ok(css.includes('.'+marker),'New Home layout CSS missing '+marker);
}
assert.ok(kite.indexOf('<SimBanner />') < kite.indexOf('stellar-kite-context'),
  'Safety and simulation banner must remain above any decorative Kite context');
const terminalNeutral=css.split('/* The legacy terminal fixes its own --t-* neutrals')[1]?.split('/* Kite resizable dock')[0]??'';
assert.ok(terminalNeutral.includes('.term-root') &&
  terminalNeutral.includes('--t-bg:var(--bg-base)') &&
  terminalNeutral.includes('--t-text:var(--text-secondary)'),
  'Kite Light/Dark terminal neutral palette remap is missing');
for(const protectedRole of ['--t-green:','--t-red:','--t-amber:']) {
  assert.ok(!terminalNeutral.includes(protectedRole),
    'Stellar terminal must not remap financial semantics: '+protectedRole);
}

assert.ok(media.includes('stellar-media-studio') &&
  media.includes("feature === 'tv' ? <TvWorkspace") &&
  media.includes(": <RadioWorkspace"),'Studio must wrap the existing media players');
for(const name of ['.stellar-rail-nav','.stellar-kite-context','.stellar-media-workspace',
  '.administration .admin-sections','.administration .directory-layout',
  '.sterling-profile-modal .profile-panel.profile-panel-redesign','.sterling-profile-modal .profile-tabs',
  '.workspace-media-deck[data-active="false"]']){
  assert.ok(css.includes(name),'Structural layout styling missing '+name);
}
assert.ok(css.includes('@media(max-width:700px)')&&css.includes('@media(max-width:960px)'),
  'Responsive stacked layouts not implemented');
assert.ok(router.includes('showStellarRail && session && <StellarRail') &&
  router.includes('granted={availableWorkspaces}') &&
  css.includes('.workspace-shell.stellar-has-rail'),
  'Stellar rail must be scoped to an authorized session and resize its app shell');
assert.ok(rail.includes('granted.map(feature') &&
  rail.includes('aria-label="Accessible workspaces"') &&
  rail.includes("navigate(administrator?'hub':'home')") &&
  rail.includes('inert={isMobile && !open}') &&
  css.includes('@media(max-width:960px)'),
  'Stellar rail must enforce permission filtering, admin Home, and a safe mobile drawer');
assert.ok(css.includes('.profile-panel > .sterling-photo-cropper') &&
  css.includes('grid-row:1/-1'), 'Photo crop must span the entire profile panel');
assert.ok(tests.includes("page.locator('.sterling-photo-cropper')") &&
  tests.includes('document.documentElement.scrollWidth'),
  'Rendered crop and horizontal-overflow acceptance must be present');
assert.ok(!/@(?:import|font-face)\b|url\s*\(/i.test(css),
  'Layout must not introduce remote or bundled proprietary font/art assets');
for(const name of ['stellar-home-hero','stellar-kite-context','stellar-media-studio',
  'stellar-navigation-rail','administration .admin-sections']){
  assert.ok(tests.includes(name),'Rendered route geometry check missing '+name);
}
assert.ok(radioTemplate.includes('id="library-app"') &&
  tvTemplate.includes('id="app-workspace"'),'Player documents no longer match known studio shells');
assert.ok(playerMaterialCss.includes('body.mode-library #library-app') &&
  playerMaterialCss.includes('#watch-up-next-rail'),
  'Stellar must style the actual Library and Space media layout, not retired shells');
assert.ok(!playerMaterialCss.split('/* Stellar media material for licence-clean Sterling players.')[1]?.includes('#spotify-app'),
  'Stellar media shell includes retired Spotify selector');
for(const token of ["'sm-bg'","'sm-surface'","'sm-text'","'sm-border'"]){
  assert.ok(playerMaterialTest.includes(token),
    'Player visual acceptance must use the current sm-* material protocol: '+token);
}
assert.ok(playerMaterialTest.includes("frame.locator('#library-app')") &&
  playerMaterialTest.includes("frame.locator('#video-player')"),
  'Media visual regression must inspect real Library and TV player surfaces');
assert.ok(mobilePalette.includes('export const isStellarNativeTheme'),
  'Native palette must own the layout activation allowlist');
for(const [name,source] of [
  ['tabs',mobileTabs],['markets',mobileMarkets],['settings',mobileSettings],['header',mobileHeader],
]){
  assert.ok(source.includes('isStellarNativeTheme(currentTheme)'),
    'Native '+name+' layout is not scoped to Stellar variants');
}
assert.ok(mobileMarkets.includes('stellarSectionIntro') &&
  mobileSettings.includes('stellarSettingsIntro') &&
  mobileTabs.includes('tabBarStyle'), 'Native layout components incomplete');
assert.ok(mobileSettings.includes('borderRadius: stellar ? 17 : palette.borderRadius.md') &&
  mobileSettings.includes('padding: stellar ? 18 : palette.spacing.md'),
  'Native settings card layout is being overwritten by Classic radius and spacing');
assert.ok(!playerMaterialTest.includes("kind === 'radio' ? '#mobile-player-sheet' : '#tv-now-playing'"),
  'Real-player tests must not require a hidden Now Playing overlay at boot');
console.log('Stellar structural source contract passed: Home, left navigation, Kite, Studio, Admin, profile, browser breakpoints and native mobile compositions.');
