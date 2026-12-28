import {execFileSync} from 'node:child_process';
import {readFileSync,writeFileSync,mkdirSync,copyFileSync,existsSync,rmSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {glyphCss} from './glyph-css.mjs';
import {v3SpacingCompat} from './media-v3-compat.mjs';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const output=path.join(root,'public/media');
// Private backend player templates are never copied into public/dist. This
// committed class manifest also supports frontend-only container contexts.
const templates=path.join(root,'../backend/app/media_templates');
if(existsSync(path.join(templates,'tv.html'))) {
  const raw=['tv','radio'].map(f=>readFileSync(path.join(templates,`${f}.html`),'utf8')).join('\n');
  writeFileSync(path.join(root,'media/player-template-classes.txt'),[...new Set(raw.match(/[^\s<>"'`]+/g))].sort().join('\n')+'\n');
}

mkdirSync(output,{recursive:true});
for(const file of ['studio.css','studio-edition.js','release-activity.js','keyboard.js','stream-health.js','experience.css','artwork.js','comfort.js','radio-sources.js','radio-bands.js','radio-catalog.js','radio-directory.js','radio-home.js','library-shell.js','extras.js','nav-stack.js','sheet-swipe.js','radio-tv-layout.js','radio-tv-layout.css','ios-safari.css','discovery-data.js','discovery.js','discovery.css','tv-discovery.js'])copyFileSync(path.join(root,'media',file),path.join(output,file));
// The app and private player documents share one edition palette and type scale.
writeFileSync(path.join(output,'studio.css'),readFileSync(path.join(root,'src/studio/tokens.css'),'utf8')+'\n'+readFileSync(path.join(root,'media/studio.css'),'utf8'));
// Refuse to publish a broken recovery controller even when CI runners are unavailable.
execFileSync(process.execPath,['--check',path.join(root,'media','stream-health.js')],{cwd:root,stdio:'inherit'});
for(const file of ['discovery-data.js','discovery.js','tv-discovery.js'])execFileSync(process.execPath,['--check',path.join(root,'media',file)],{cwd:root,stdio:'inherit'});
// Tailwind v4 (@tailwindcss/cli). space-*/divide-* keep their v3 selectors via a
// generated, git-ignored file imported by media/utilities.css.
const themeColours=Object.fromEntries([...readFileSync(path.join(root,'media/utilities.css'),'utf8').matchAll(/--color-([a-z0-9-]+):\s*([^;]+);/g)].map(m=>[m[1],m[2].trim()]));
const manifestTokens=readFileSync(path.join(root,'media/player-template-classes.txt'),'utf8').split('\n').filter(Boolean);
writeFileSync(path.join(root,'media/v3-compat.generated.css'),v3SpacingCompat(manifestTokens,themeColours).css);
execFileSync(process.execPath,[path.join(root,'node_modules/@tailwindcss/cli/dist/index.mjs'),'-i','media/utilities.css','-o','public/media/interface.css','--minify'],{cwd:root,stdio:'inherit'});
// Icons are original Sterling Glyphs drawn as CSS masks (<i class="sg sg-name">).
// The players use the device's own fonts, so no icon font or typeface ships.
writeFileSync(path.join(output,'glyphs.css'),glyphCss());
for(const stale of ['icons.css','fonts.css'])rmSync(path.join(output,stale),{force:true});

copyFileSync(path.join(root,'node_modules/hls.js/dist/hls.min.js'),path.join(output,'hls.min.js'));

copyFileSync(path.join(root,'src/studio/previewParity/preview.css'),path.join(output,'studio-preview.css'));
