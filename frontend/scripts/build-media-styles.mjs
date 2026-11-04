import {execFileSync} from 'node:child_process';
import {readFileSync,writeFileSync,mkdirSync,copyFileSync,existsSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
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
for(const file of ['release-activity.js','keyboard.js','stream-health.js','experience.css','artwork.js','comfort.js','radio-sources.js','radio-bands.js','radio-catalog.js','radio-directory.js','radio-home.js','spotify-shell.js','extras.js','nav-stack.js','sheet-swipe.js','radio-tv-layout.js','radio-tv-layout.css','discovery-data.js','discovery.js','discovery.css','tv-discovery.js'])copyFileSync(path.join(root,'media',file),path.join(output,file));
// Refuse to publish a broken recovery controller even when CI runners are unavailable.
execFileSync(process.execPath,['--check',path.join(root,'media','stream-health.js')],{cwd:root,stdio:'inherit'});
for(const file of ['discovery-data.js','discovery.js','tv-discovery.js'])execFileSync(process.execPath,['--check',path.join(root,'media',file)],{cwd:root,stdio:'inherit'});
execFileSync(process.execPath,[path.join(root,'node_modules/tailwindcss/lib/cli.js'),'-c','tailwind.media.config.mjs','-i','media/utilities.css','-o','public/media/interface.css','--minify'],{cwd:root,stdio:'inherit'});
// Embed font files: opaque-origin media sandboxes cannot rely on same-origin
// font CORS. Data URLs keep fonts available without widening iframe access.
const embed=(file,mime)=>`data:${mime};base64,${readFileSync(file).toString('base64')}`;
const fa=path.join(root,'node_modules/@fortawesome/fontawesome-free');
let icons=['fontawesome','solid','regular','brands'].map(name=>readFileSync(path.join(fa,`css/${name}.min.css`),'utf8')).join('\n');
icons=icons.replace(/,url\([^)]*\.ttf\) format\("truetype"\)/g,'');
icons=icons.replace(/url\(\.\.\/webfonts\/([^\)]+)\)/g,(_,name)=>`url(${embed(path.join(fa,'webfonts',name),name.endsWith('.woff2')?'font/woff2':'font/ttf')})`);
writeFileSync(path.join(output,'icons.css'),icons);
let fonts='';
for(const family of ['inter','roboto']) {
  for(const weight of [400,500,600,700,800]) {
    const font=path.join(root,`node_modules/@fontsource/${family}/files/${family}-latin-${weight}-normal.woff2`);
    fonts+=`@font-face{font-family:${family==='inter'?'Inter':'Roboto'};font-style:normal;font-weight:${weight};font-display:swap;src:url(${embed(font,'font/woff2')}) format('woff2')}\n`;
  }
}
writeFileSync(path.join(output,'fonts.css'),fonts);

copyFileSync(path.join(root,'node_modules/hls.js/dist/hls.min.js'),path.join(output,'hls.min.js'));
