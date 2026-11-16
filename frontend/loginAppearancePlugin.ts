import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import type {Plugin} from 'vite';
import {THEME_PRESETS} from './src/appearance/catalog';

/** Share public presentation data, never the authenticated app entrypoint. */
export function publicLoginAppearance(): Plugin {
  const render = () => readFileSync(fileURLToPath(new URL('./public/login.html',import.meta.url)),'utf8')
    .replace(/\/\* LOGIN_PALETTES_START \*\/[\s\S]*?\/\* LOGIN_PALETTES_END \*\//,
      `/* LOGIN_PALETTES_START */${JSON.stringify(Object.fromEntries(THEME_PRESETS.map(p=>[p.id,[p.bg,p.surface,p.text,p.accent,p.dark]])))}/* LOGIN_PALETTES_END */`);
  return {
    name:'sterling-public-login-appearance',
    generateBundle(){this.emitFile({type:'asset',fileName:'login.html',source:render()});},
    configureServer(server){server.middlewares.use((req,res,next)=>{
      if(req.url?.split('?')[0]!=='/login.html')return next();
      res.setHeader('Content-Type','text/html');res.setHeader('Cache-Control','no-store');res.end(render());
    });},
  };
}
